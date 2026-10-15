"""Explicit admin-run import of unvalidated care-template drafts and catalog text."""
import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

from config_schema import validate_template
from db import get_db, init_db

SEED_DIR = Path(__file__).parent / "seed"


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


def seed(db, actor_id):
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
            continue
        db.care_templates.insert_one({**item, "id": item["key"] + ":" + str(item["version"]),
                                      "validated_by": None, "validated_at": None,
                                      "created_by": actor_id, "created_at": now})
        db.config_audit.insert_one({"actor_id": actor_id, "role": "admin", "action": "seed_draft",
                                    "target_type": "care_template", "target_id": item["key"],
                                    "before": None, "after": {"version": item["version"], "status": "draft"},
                                    "created_at": now})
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
    return created


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import unvalidated Netra-Screen care template drafts")
    parser.add_argument("--actor-id", type=int, required=True, help="Authorized admin user ID")
    parser.add_argument("--confirm", action="store_true", help="Explicitly apply to configured MongoDB")
    arguments = parser.parse_args()
    if not arguments.confirm:
        parser.error("--confirm is required; nothing was written")
    _refuse_atlas_seed()
    database = get_db()
    admin = database.users.find_one({"id": arguments.actor_id, "role": "admin"})
    if not admin:
        parser.error("Actor ID must belong to an admin account")
    init_db(database)
    print(f"Imported {seed(database, arguments.actor_id)} unvalidated draft templates")
