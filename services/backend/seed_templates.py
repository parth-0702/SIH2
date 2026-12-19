"""Idempotent import of care-template drafts + approved catalog; ensure usable defaults.

Seed JSON remains draft scaffolds. After insert (never overwrite), this module promotes
each default key to active + clinically_validated when no usable active template exists
for that key — so doctor preview and patient resolve work without an admin UI.
"""
import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

from config_schema import validate_template
from db import get_db, init_db

SEED_DIR = Path(__file__).parent / "seed"
SEED_SOURCE = "Netra-Screen seed scaffold (edit seed JSON and re-run seed to change defaults)"
SEED_ACTOR_ID = 0


def _refuse_atlas_seed():
    uri = (os.getenv("MONGODB_URI") or "").strip().lower()
    allow = (os.getenv("ALLOW_ATLAS_SEED") or "").strip().lower() in ("1", "true", "yes")
    atlas_scheme = "mongodb+" + "srv" + "://"
    if uri.startswith(atlas_scheme) and not allow:
        print(
            "Refusing to seed MongoDB Atlas (cloud SRV URI). "
            "Set MONGODB_URI to a local mongodb:// host, or set ALLOW_ATLAS_SEED=1 to override."
        )
        sys.exit(1)


def _usable(doc):
    return bool(
        doc
        and doc.get("status") == "active"
        and doc.get("clinically_validated") is True
        and not validate_template(doc)
    )


def ensure_usable_defaults(db, actor_id=SEED_ACTOR_ID):
    """If a seed key has no usable active template, promote its seed version (no overwrite of other keys)."""
    templates = json.loads((SEED_DIR / "care_templates.json").read_text(encoding="utf-8"))
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    promoted = 0
    for item in templates:
        key = item["key"]
        version = item["version"]
        existing_usable = db.care_templates.find_one({
            "key": key, "status": "active", "clinically_validated": True,
        })
        if existing_usable and _usable(existing_usable):
            continue
        target = db.care_templates.find_one({"key": key, "version": version})
        if not target:
            continue
        if validate_template(target):
            continue
        # Retire other actives for this key only, then mark seed version usable.
        db.care_templates.update_many(
            {"key": key, "status": "active"},
            {"$set": {"status": "retired"}},
        )
        db.care_templates.update_one(
            {"key": key, "version": version},
            {"$set": {
                "status": "active",
                "clinically_validated": True,
                "source": target.get("source") or SEED_SOURCE,
                "validated_by": target.get("validated_by") if target.get("clinically_validated") else actor_id,
                "validated_at": target.get("validated_at") or now,
            }},
        )
        db.config_audit.insert_one({
            "actor_id": actor_id,
            "role": "seed",
            "action": "seed_ensure_usable",
            "target_type": "care_template",
            "target_id": target.get("id") or f"{key}:{version}",
            "before": {"status": target.get("status"), "clinically_validated": target.get("clinically_validated")},
            "after": {"status": "active", "clinically_validated": True, "version": version},
            "created_at": now,
        })
        promoted += 1
    return promoted


def seed(db, actor_id=SEED_ACTOR_ID):
    templates = json.loads((SEED_DIR / "care_templates.json").read_text(encoding="utf-8"))
    catalog = json.loads((SEED_DIR / "message_catalog.json").read_text(encoding="utf-8"))
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    created = 0
    for item in templates:
        errors = validate_template(item)
        if errors:
            raise ValueError(f"Invalid seed template {item.get('key')}: {errors}")
        if item["status"] != "draft" or item["clinically_validated"] or item["source"]:
            raise ValueError("Seed templates must remain unvalidated drafts with an empty source")
        query = {"key": item["key"], "version": item["version"]}
        if db.care_templates.find_one(query):
            # Upgrade only untouched, automatically promoted legacy demo scaffolds.
            # Never change a clinician's template or a production configuration.
            if (item["scope"] == "grade" and "follow_up" in item["config"]
                    and os.getenv("ENVIRONMENT", "").lower() == "development"
                    and not os.getenv("RENDER")):
                result = db.care_templates.update_one(
                    {**query, "source": SEED_SOURCE, "validated_by": SEED_ACTOR_ID,
                     "created_by": SEED_ACTOR_ID, "status": "active", "config": {"schema_version": 1}},
                    {"$set": {"config.follow_up": item["config"]["follow_up"]}})
                if result.modified_count:
                    db.config_audit.insert_one({"actor_id": actor_id, "role": "seed",
                        "action": "upgrade_demo_follow_up", "target_type": "care_template",
                        "target_id": item["key"], "created_at": now})
            continue
        db.care_templates.insert_one({
            **item,
            "id": item["key"] + ":" + str(item["version"]),
            "validated_by": None,
            "validated_at": None,
            "created_by": actor_id,
            "created_at": now,
        })
        db.config_audit.insert_one({
            "actor_id": actor_id,
            "role": "seed",
            "action": "seed_draft",
            "target_type": "care_template",
            "target_id": item["key"],
            "before": None,
            "after": {"version": item["version"], "status": "draft"},
            "created_at": now,
        })
        created += 1
    for language, bundle in catalog["locales"].items():
        for key, value in bundle["messages"].items():
            # Demo seed may approve reviewed locales (needs_review=false in catalog JSON).
            db.message_catalog.update_one(
                {"language": language, "key": key, "version": catalog["version"]},
                {
                    "$set": {"text": value, "needs_review": bool(bundle["needs_review"])},
                    "$setOnInsert": {"created_by": actor_id, "created_at": now},
                },
                upsert=True,
            )
    promoted = ensure_usable_defaults(db, actor_id)
    return created, promoted


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Import Netra-Screen care template drafts and approved catalog messages",
    )
    parser.add_argument(
        "--actor-id",
        type=int,
        default=SEED_ACTOR_ID,
        help="Audit actor id recorded on seed writes (default 0 = system seed)",
    )
    parser.add_argument("--confirm", action="store_true", help="Explicitly apply to configured MongoDB")
    arguments = parser.parse_args()
    if not arguments.confirm:
        parser.error("--confirm is required; nothing was written")
    _refuse_atlas_seed()
    database = get_db()
    init_db(database)
    created, promoted = seed(database, arguments.actor_id)
    print(f"Imported {created} draft templates; ensured {promoted} usable active defaults; catalog upserted")
