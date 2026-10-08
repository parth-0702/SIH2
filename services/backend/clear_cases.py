"""
clear_cases.py — Script to remove all cases entries across all logins.
Cleans up:
1. MongoDB Atlas: cases, case_events, and GridFS images (fs.files, fs.chunks)
2. Local SQLite netra.db: cases and case_events (if present)
3. Local uploads: legacy photos, heatmaps, and pdfs
Leaves all user accounts and login credentials intact.
"""
import sys
import os
import sqlite3
from pathlib import Path

backend_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(backend_dir))

from db import get_db, ping_db

def clear_all_cases():
    print("=" * 60)
    print("  NETRA-SCREEN: CLEAR ALL CASES")
    print("=" * 60)

    # 1. MongoDB Atlas Cleanup
    print("\n[1/3] Connecting to MongoDB Atlas...")
    if not ping_db():
        print("ERROR: Could not ping MongoDB Atlas.")
        sys.exit(1)

    db = get_db()
    users_before = db.users.count_documents({})
    cases_before = db.cases.count_documents({})
    events_before = db.case_events.count_documents({})
    fs_files_before = db.fs.files.count_documents({})
    fs_chunks_before = db.fs.chunks.count_documents({})

    print(f"  Current MongoDB state:")
    print(f"    - Users: {users_before} (will NOT be touched)")
    print(f"    - Cases: {cases_before}")
    print(f"    - Case Events: {events_before}")
    print(f"    - GridFS files: {fs_files_before}")
    print(f"    - GridFS chunks: {fs_chunks_before}")

    cases_res = db.cases.delete_many({})
    events_res = db.case_events.delete_many({})
    files_res = db.fs.files.delete_many({})
    chunks_res = db.fs.chunks.delete_many({})

    users_after = db.users.count_documents({})
    cases_after = db.cases.count_documents({})
    events_after = db.case_events.count_documents({})
    fs_files_after = db.fs.files.count_documents({})

    print(f"\n  MongoDB deletion results:")
    print(f"    - Deleted cases: {cases_res.deleted_count} (remaining: {cases_after})")
    print(f"    - Deleted case_events: {events_res.deleted_count} (remaining: {events_after})")
    print(f"    - Deleted GridFS files: {files_res.deleted_count} (remaining: {fs_files_after})")
    print(f"    - Deleted GridFS chunks: {chunks_res.deleted_count}")
    print(f"    - Active users preserved: {users_after} accounts")

    # 2. SQLite netra.db Cleanup
    print("\n[2/3] Checking local SQLite netra.db...")
    sqlite_path = backend_dir / "netra.db"
    if sqlite_path.exists():
        try:
            conn = sqlite3.connect(str(sqlite_path))
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM cases")
            sq_cases_before = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM case_events")
            sq_events_before = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM users")
            sq_users_before = cur.fetchone()[0]

            cur.execute("DELETE FROM cases")
            cur.execute("DELETE FROM case_events")
            conn.commit()
            cur.execute("VACUUM")
            conn.commit()

            cur.execute("SELECT COUNT(*) FROM cases")
            sq_cases_after = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM users")
            sq_users_after = cur.fetchone()[0]
            conn.close()

            print(f"  SQLite netra.db:")
            print(f"    - Deleted cases: {sq_cases_before} (remaining: {sq_cases_after})")
            print(f"    - Deleted case_events: {sq_events_before}")
            print(f"    - Users preserved: {sq_users_after} accounts")
        except Exception as e:
            print(f"  SQLite netra.db cleanup warning: {e}")
    else:
        print("  netra.db not found, skipping SQLite.")

    # 3. Local Uploads Cleanup
    print("\n[3/3] Checking local uploads directory...")
    uploads_dir = backend_dir / "uploads"
    deleted_upload_files = 0
    if uploads_dir.exists():
        for root, dirs, files in os.walk(str(uploads_dir)):
            for f in files:
                file_path = Path(root) / f
                try:
                    file_path.unlink()
                    deleted_upload_files += 1
                except Exception as e:
                    print(f"    Could not remove {file_path}: {e}")
        print(f"  Cleaned {deleted_upload_files} legacy upload files.")
    else:
        print("  Uploads directory not found.")

    print("\n" + "=" * 60)
    print("  ALL CASES REMOVED SUCCESSFULLY ACROSS ALL LOGINS.")
    print("=" * 60 + "\n")

if __name__ == "__main__":
    clear_all_cases()
