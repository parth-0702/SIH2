"""
migrate_sqlite_to_mongo.py — Safe, repeatable migration from SQLite to MongoDB Atlas & GridFS.

Usage:
    # 1. Dry run validation (does not write to MongoDB):
    python migrate_sqlite_to_mongo.py --dry-run

    # 2. Execute migration:
    python migrate_sqlite_to_mongo.py

Options:
    --sqlite-path PATH     Path to SQLite netra.db (default: services/backend/netra.db)
    --mongo-uri URI        MongoDB connection string (defaults to MONGODB_URI env var)
    --mongo-db NAME        MongoDB database name (defaults to MONGODB_DB_NAME or netrascreen)
    --uploads-dir DIR      Directory containing local photos (default: services/backend/uploads)
    --dry-run              Inspect and validate relationships without modifying MongoDB
"""
import os
import sys
import argparse
import sqlite3
import logging
from pathlib import Path
from typing import Dict, Any

from pymongo import MongoClient
import gridfs
from bson import ObjectId

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("migration")

BASE_DIR = Path(__file__).resolve().parent


def migrate(sqlite_path: Path, mongo_uri: str, mongo_db_name: str, uploads_dir: Path, dry_run: bool = False):
    if not sqlite_path.is_file():
        logger.error("Source SQLite database not found at: %s", sqlite_path)
        sys.exit(1)

    if not mongo_uri:
        logger.error("MongoDB URI is required. Supply via --mongo-uri or set MONGODB_URI.")
        sys.exit(1)

    logger.info("=" * 60)
    logger.info("  NETRA-SCREEN SQLITE -> MONGODB ATLAS MIGRATION")
    logger.info("  Mode       : %s", "DRY RUN (Read-Only Validation)" if dry_run else "LIVE MIGRATION")
    logger.info("  SQLite DB  : %s", sqlite_path)
    logger.info("  MongoDB DB : %s", mongo_db_name)
    logger.info("  Uploads Dir: %s", uploads_dir)
    logger.info("=" * 60)

    # 1. Connect to SQLite
    sqlite_conn = sqlite3.connect(str(sqlite_path))
    sqlite_conn.row_factory = sqlite3.Row

    # 2. Connect to MongoDB
    client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
    try:
        client.admin.command("ping")
        logger.info("Successfully connected to MongoDB Atlas.")
    except Exception as e:
        logger.error("Failed to connect to MongoDB Atlas: %s", e)
        sys.exit(1)

    db = client[mongo_db_name]
    fs = gridfs.GridFS(db)

    # 3. Read SQLite Users
    users_rows = sqlite_conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
    logger.info("Found %d users in SQLite.", len(users_rows))

    user_id_set = set()
    users_to_migrate = []
    for r in users_rows:
        user_dict = dict(r)
        user_id_set.add(user_dict["id"])
        users_to_migrate.append(user_dict)

    # 4. Read SQLite Cases
    cases_rows = sqlite_conn.execute("SELECT * FROM cases ORDER BY submitted_at ASC").fetchall()
    logger.info("Found %d cases in SQLite.", len(cases_rows))

    # 5. Read SQLite Case Events
    events_rows = sqlite_conn.execute("SELECT * FROM case_events ORDER BY created_at ASC").fetchall()
    logger.info("Found %d case events in SQLite.", len(events_rows))

    # Relationship verification
    orphaned_cases = []
    for c in cases_rows:
        if c["assigned_doctor_id"] not in user_id_set:
            orphaned_cases.append((c["id"], "assigned_doctor_id", c["assigned_doctor_id"]))
        if c["health_worker_id"] not in user_id_set:
            orphaned_cases.append((c["id"], "health_worker_id", c["health_worker_id"]))

    if orphaned_cases:
        logger.warning("Found %d relationship inconsistencies in cases: %s", len(orphaned_cases), orphaned_cases[:5])

    # Scan and match images
    matched_photos = 0
    missing_photos = 0
    matched_heatmaps = 0

    cases_payload = []
    gridfs_ops = []

    for c in cases_rows:
        cdict = dict(c)
        case_id = cdict["id"]
        img_path_str = cdict.get("image_path", "")
        hm_path_str = cdict.get("heatmap_path", "")

        photo_file_id = None
        heatmap_file_id = None

        if img_path_str and img_path_str != "simulated":
            # Check local file in uploads_dir or as specified
            p = Path(img_path_str)
            if not p.is_file():
                p = uploads_dir / p.name
            if p.is_file():
                matched_photos += 1
                photo_bytes = p.read_bytes()
                mime = "image/jpeg" if p.suffix.lower() in (".jpg", ".jpeg") else "image/png"
                gridfs_ops.append({
                    "bytes": photo_bytes,
                    "filename": f"{case_id}-photo",
                    "content_type": mime,
                    "metadata": {"case_id": case_id, "type": "photo"},
                    "setter": "image_file_id",
                    "case_id": case_id,
                })
            else:
                missing_photos += 1
                logger.warning("Case %s references an unavailable image file", case_id)

        if hm_path_str and hm_path_str != "simulated":
            hp = Path(hm_path_str)
            if not hp.is_file():
                hp = uploads_dir / "heatmaps" / hp.name
            if hp.is_file():
                matched_heatmaps += 1
                hm_bytes = hp.read_bytes()
                gridfs_ops.append({
                    "bytes": hm_bytes,
                    "filename": f"{case_id}-heatmap",
                    "content_type": "image/png",
                    "metadata": {"case_id": case_id, "type": "heatmap"},
                    "setter": "heatmap_file_id",
                    "case_id": case_id,
                })

        cases_payload.append(cdict)

    # Print Dry Run Summary
    logger.info("-" * 60)
    logger.info("  MIGRATION SUMMARY")
    logger.info("-" * 60)
    logger.info("  Users to migrate     : %d", len(users_to_migrate))
    logger.info("  Cases to migrate     : %d", len(cases_payload))
    logger.info("    Real cases         : %d", sum(1 for c in cases_payload if not c.get("simulated")))
    logger.info("    Simulated cases    : %d", sum(1 for c in cases_payload if c.get("simulated")))
    logger.info("  Case events          : %d", len(events_rows))
    logger.info("  Photos found on disk : %d (missing: %d)", matched_photos, missing_photos)
    logger.info("  Heatmaps found       : %d", matched_heatmaps)
    logger.info("-" * 60)

    if dry_run:
        logger.info("DRY RUN COMPLETE. No data was written to MongoDB.")
        return

    # Execute LIVE migration
    from case_identity import FIELDS, REFERENCE, legacy_identity, write_identity
    from private_records import check_key
    check_key()
    logger.info("Proceeding with live write to MongoDB...")

    # 1. Upsert users
    users_col = db.users
    for u in users_to_migrate:
        users_col.replace_one({"id": u["id"]}, u, upsert=True)
    logger.info("Migrated %d users into MongoDB.", len(users_to_migrate))

    # 2. Upload GridFS files and link to cases
    case_file_map: Dict[str, Dict[str, str]] = {}
    for op in gridfs_ops:
        cid = op["case_id"]
        # Check if file already exists in GridFS to ensure repeatability
        existing = fs.find_one({"metadata.case_id": cid, "metadata.type": op["metadata"]["type"]})
        if existing:
            fid = str(existing._id)
        else:
            fid = str(fs.put(
                op["bytes"],
                filename=op["filename"],
                content_type=op["content_type"],
                metadata=op["metadata"],
            ))
        if cid not in case_file_map:
            case_file_map[cid] = {}
        case_file_map[cid][op["setter"]] = fid

    logger.info("Processed %d GridFS files.", len(gridfs_ops))

    # 3. Upsert cases
    cases_col = db.cases
    for c in cases_payload:
        cid = c["id"]
        for field in ("image_path", "heatmap_path"):
            if c.get(field) != "simulated":
                c[field] = None
        if cid in case_file_map:
            for field, fid in case_file_map[cid].items():
                c[field] = fid
                if field == "image_file_id":
                    c["image_path"] = f"gridfs://{fid}"
                elif field == "heatmap_file_id":
                    c["heatmap_path"] = f"gridfs://{fid}"
        existing = cases_col.find_one({"id": cid}, {REFERENCE: 1})
        if not c.get("simulated"):
            c[REFERENCE] = write_identity(db, cid, legacy_identity(c))
            for field in FIELDS:
                c.pop(field, None)
        cases_col.replace_one({"id": cid}, c, upsert=True)
        if existing and existing.get(REFERENCE):
            db.case_identities.delete_one({"_id": existing[REFERENCE], "case_id": cid})
    logger.info("Migrated %d cases into MongoDB.", len(cases_payload))

    # 4. Upsert case events
    events_col = db.case_events
    for e in events_rows:
        ed = dict(e)
        events_col.update_one(
            {"case_id": ed["case_id"], "event_type": ed["event_type"], "created_at": ed["created_at"]},
            {"$set": ed},
            upsert=True,
        )
    logger.info("Migrated %d case events into MongoDB.", len(events_rows))

    # 5. Ensure indexes
    from db import init_db
    init_db(db)

    logger.info("=" * 60)
    logger.info("  MIGRATION FINISHED SUCCESSFULLY!")
    logger.info("  Original SQLite file remained untouched at: %s", sqlite_path)
    logger.info("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate Netra-Screen SQLite database to MongoDB Atlas.")
    parser.add_argument("--sqlite-path", default=str(BASE_DIR / "netra.db"), help="Path to SQLite database")
    parser.add_argument("--mongo-uri", default=os.getenv("MONGODB_URI", ""), help="MongoDB connection URI")
    parser.add_argument("--mongo-db", default=os.getenv("MONGODB_DB_NAME", "netrascreen"), help="MongoDB database name")
    parser.add_argument("--uploads-dir", default=str(BASE_DIR / "uploads"), help="Path to uploads directory")
    parser.add_argument("--dry-run", action="store_true", help="Perform validation without writing to MongoDB")

    args = parser.parse_args()
    migrate(
        sqlite_path=Path(args.sqlite_path),
        mongo_uri=args.mongo_uri,
        mongo_db_name=args.mongo_db,
        uploads_dir=Path(args.uploads_dir),
        dry_run=args.dry_run,
    )
