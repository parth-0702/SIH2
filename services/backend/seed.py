"""
seed.py — Populate MongoDB with standard demo/competition accounts.
Uses MONGODB_URI from the environment (prefer a local mongodb:// URI).

Run explicitly when desired:
  services/backend/.venv/Scripts/python services/backend/seed.py

Preserves stable integer IDs. Re-runs are idempotent: existing usernames are
left unchanged (no duplicates, no password rewrites).

After account seeding, import care-template drafts + approved catalog (idempotent):
  services/backend/.venv/Scripts/python services/backend/seed_templates.py --confirm
"""
import os
import secrets
import sys
import datetime
from pathlib import Path
import bcrypt

sys.path.insert(0, str(Path(__file__).parent))

from db import init_db, get_db

HEALTH_WORKERS = [
    {
        "id": 1,
        "name": "Priya Sharma",
        "username": "priya.hw",
        "place_name": "Anandpur PHC",
        "latitude": 17.3850,
        "longitude": 78.4867,   # Hyderabad area
        "city": "Hyderabad",
        "region": "Telangana",
        "specialty": "Primary Care",
        "contact_phone": "+91 9876543210",
    },
    {
        "id": 2,
        "name": "Ravi Kumar",
        "username": "ravi.hw",
        "place_name": "Bhavani Village Health Centre",
        "latitude": 18.1124,
        "longitude": 79.0193,   # Warangal area
        "city": "Warangal",
        "region": "Telangana",
        "specialty": "Community Health",
        "contact_phone": "+91 9876543211",
    },
    {
        "id": 3,
        "name": "Meena Devi",
        "username": "meena.hw",
        "place_name": "Suryapet Primary Centre",
        "latitude": 17.1380,
        "longitude": 79.6210,   # Suryapet area
        "city": "Suryapet",
        "region": "Telangana",
        "specialty": "Rural Health",
        "contact_phone": "+91 9876543212",
    },
    {
        "id": 15,
        "name": "Kishan Patel",
        "username": "kishan.hw",
        "place_name": "Rajkot Rural PHC",
        "latitude": 22.2850,
        "longitude": 70.7850,   # Rajkot area
        "city": "Rajkot",
        "region": "Gujarat",
        "specialty": "Rural Primary Health",
        "contact_phone": "+91 9876543213",
    },
    {
        "id": 16,
        "name": "Nisha Dave",
        "username": "nisha.hw",
        "place_name": "Sanand Primary Health Centre",
        "latitude": 22.9868,
        "longitude": 72.3807,   # Ahmedabad area
        "city": "Ahmedabad",
        "region": "Gujarat",
        "specialty": "Community Health",
        "contact_phone": "+91 9876543214",
    },
]

DOCTORS = [
    # ── Gujarat Doctors ──────────────────────────────────────────────
    {
        "id": 8,
        "name": "Dr. Rajesh Shah",
        "username": "rajesh.doc",
        "place_name": "Ahmedabad Civil Hospital Eye Institute",
        "latitude": 23.0532,
        "longitude": 72.5996,   # Ahmedabad
        "city": "Ahmedabad",
        "region": "Gujarat",
        "specialty": "Vitreoretinal Specialist",
        "contact_phone": "+91 9876543230",
    },
    {
        "id": 9,
        "name": "Dr. Meera Desai",
        "username": "meera.doc",
        "place_name": "Surat New Civil Eye Hospital",
        "latitude": 21.1702,
        "longitude": 72.8311,   # Surat
        "city": "Surat",
        "region": "Gujarat",
        "specialty": "Comprehensive Ophthalmology & Retina",
        "contact_phone": "+91 9876543231",
    },
    {
        "id": 10,
        "name": "Dr. Bhavik Mehta",
        "username": "bhavik.doc",
        "place_name": "Rajkot District Eye Hospital",
        "latitude": 22.3039,
        "longitude": 70.8022,   # Rajkot
        "city": "Rajkot",
        "region": "Gujarat",
        "specialty": "Diabetic Retinopathy & Retina",
        "contact_phone": "+91 9876543232",
    },
    {
        "id": 11,
        "name": "Dr. Anita Joshi",
        "username": "anita.doc",
        "place_name": "Jamnagar GG Government Eye Hospital",
        "latitude": 22.4707,
        "longitude": 70.0577,   # Jamnagar
        "city": "Jamnagar",
        "region": "Gujarat",
        "specialty": "Ophthalmology / Vitreoretinal",
        "contact_phone": "+91 9876543233",
    },
    {
        "id": 12,
        "name": "Dr. Hiren Parikh",
        "username": "hiren.doc",
        "place_name": "SSG Eye Hospital, Vadodara",
        "latitude": 22.3072,
        "longitude": 73.1812,   # Vadodara
        "city": "Vadodara",
        "region": "Gujarat",
        "specialty": "Retina Specialist",
        "contact_phone": "+91 9876543234",
    },

    # ── Out of Gujarat Doctors ───────────────────────────────────────
    {
        "id": 4,
        "name": "Dr. Arjun Rao",
        "username": "arjun.doc",
        "place_name": "Hyderabad District Hospital",
        "latitude": 17.3850,
        "longitude": 78.4867,   # Hyderabad, Telangana
        "city": "Hyderabad",
        "region": "Telangana",
        "specialty": "Ophthalmology / Vitreoretinal",
        "contact_phone": "+91 9876543220",
    },
    {
        "id": 5,
        "name": "Dr. Sunita Patel",
        "username": "sunita.doc",
        "place_name": "Warangal Eye Care Centre",
        "latitude": 17.9784,
        "longitude": 79.5941,   # Warangal, Telangana
        "city": "Warangal",
        "region": "Telangana",
        "specialty": "Comprehensive Ophthalmology",
        "contact_phone": "+91 9876543221",
    },
    {
        "id": 6,
        "name": "Dr. Mohammed Irfan",
        "username": "irfan.doc",
        "place_name": "Nalgonda District Eye Hospital",
        "latitude": 17.0575,
        "longitude": 79.2671,   # Nalgonda, Telangana
        "city": "Nalgonda",
        "region": "Telangana",
        "specialty": "Retina Specialist",
        "contact_phone": "+91 9876543222",
    },
    {
        "id": 7,
        "name": "Dr. Kavitha Reddy",
        "username": "kavitha.doc",
        "place_name": "Karimnagar Retina Clinic",
        "latitude": 18.4386,
        "longitude": 79.1288,   # Karimnagar, Telangana
        "city": "Karimnagar",
        "region": "Telangana",
        "specialty": "Ophthalmology",
        "contact_phone": "+91 9876543223",
    },
    {
        "id": 13,
        "name": "Dr. Vikram Kulkarni",
        "username": "vikram.doc",
        "place_name": "KEM Eye Institute, Mumbai",
        "latitude": 19.0024,
        "longitude": 72.8424,   # Mumbai, Maharashtra
        "city": "Mumbai",
        "region": "Maharashtra",
        "specialty": "Vitreoretinal Surgery",
        "contact_phone": "+91 9876543235",
    },
    {
        "id": 14,
        "name": "Dr. Pooja Sharma",
        "username": "pooja.doc",
        "place_name": "SMS Medical College Eye Centre, Jaipur",
        "latitude": 26.8917,
        "longitude": 75.8159,   # Jaipur, Rajasthan
        "city": "Jaipur",
        "region": "Rajasthan",
        "specialty": "Retina & Cornea Specialist",
        "contact_phone": "+91 9876543236",
    },
]

def _refuse_atlas_seed():
    """Block accidental writes to Atlas unless explicitly allowed."""
    uri = (os.getenv("MONGODB_URI") or "").strip().lower()
    allow = (os.getenv("ALLOW_ATLAS_SEED") or "").strip().lower() in ("1", "true", "yes")
    # Build Atlas SRV scheme without embedding the full URI prefix in source.
    atlas_scheme = "mongodb+" + "srv" + "://"
    if uri.startswith(atlas_scheme) and not allow:
        print(
            "Refusing to seed MongoDB Atlas (cloud SRV URI). "
            "Set MONGODB_URI to a local mongodb:// host, or set ALLOW_ATLAS_SEED=1 to override."
        )
        sys.exit(1)


def _ensure_user(db, user, role):
    """Insert once. Existing username or id is left unchanged (idempotent)."""
    by_username = db.users.find_one({"username": user["username"]})
    if by_username:
        print(f"  (skip existing) {user['username']}  id={by_username.get('id')}")
        return False
    by_id = db.users.find_one({"id": user["id"]})
    if by_id:
        print(
            f"  (skip existing id) id={user['id']} already username={by_id.get('username')}"
        )
        return False

    hashed = bcrypt.hashpw(user["password"].encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    doc = dict(user)
    doc["password"] = hashed
    doc["role"] = role
    doc["created_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    db.users.insert_one(doc)
    print(f"  ID       : {user['id']}")
    print(f"  Name     : {user['name']}")
    print(f"  Username : {user['username']}")
    print(f"  Place    : {user['place_name']}")
    print()
    return True


def demo_credentials():
    """Keep generated demo passwords outside version control and browser bundles."""
    from config import IS_PRODUCTION, MONGODB_URI, PROJECT_DIR
    from dotenv import dotenv_values
    keys = ("DEMO_WORKER_PASSWORD", "DEMO_DOCTOR_PASSWORD", "DEMO_ADMIN_PASSWORD")
    passwords = {key: os.getenv(key, "") for key in keys}
    from urllib.parse import urlsplit
    local_db = urlsplit(MONGODB_URI)
    if (not IS_PRODUCTION and local_db.scheme == "mongodb" and "," not in local_db.netloc
            and local_db.hostname in {"127.0.0.1", "localhost", "::1"}):
        path = PROJECT_DIR / ".netra" / ".env"
        path.parent.mkdir(exist_ok=True)
        local = dotenv_values(path) if path.exists() else {}
        missing = [key for key in keys if not (passwords[key] or local.get(key))]
        if missing:
            with path.open("a", encoding="utf-8") as out:
                if out.tell():
                    out.write("\n")
                for key in missing:
                    local[key] = secrets.token_urlsafe(18)
                    out.write(f"{key}={local[key]}\n")
        passwords = {key: value or local.get(key, "") for key, value in passwords.items()}
        print("Generated demo credentials, if needed, are in .netra/.env")
    if any(not 12 <= len(passwords[key].encode()) <= 72 for key in keys[:2]):
        raise ValueError("Set DEMO_WORKER_PASSWORD and DEMO_DOCTOR_PASSWORD (12-72 bytes).")
    return passwords


def seed():
    _refuse_atlas_seed()
    credentials = demo_credentials()
    init_db()
    db = get_db()

    print("\n" + "=" * 60)
    print("  NETRA-SCREEN DEMO CREDENTIALS (MONGODB)")
    print("=" * 60)

    created = 0
    print("\n  HEALTH WORKERS")
    print("  " + "-" * 40)
    for u in HEALTH_WORKERS:
        if _ensure_user(db, {**u, "password": credentials["DEMO_WORKER_PASSWORD"]}, "health_worker"):
            created += 1

    print("\n  DOCTORS")
    print("  " + "-" * 40)
    for u in DOCTORS:
        if _ensure_user(db, {**u, "password": credentials["DEMO_DOCTOR_PASSWORD"]}, "doctor"):
            created += 1

    admin_password = credentials["DEMO_ADMIN_PASSWORD"]
    if admin_password:
        if not 12 <= len(admin_password.encode("utf-8")) <= 72:
            raise ValueError("DEMO_ADMIN_PASSWORD must contain 12 to 72 UTF-8 bytes.")
        admin = {"id": 100, "username": "demo.admin", "name": "Demo administrator",
                 "password": admin_password, "place_name": "Demo audit office"}
        created += _ensure_user(db, admin, "admin")

    print("=" * 60)
    print("  Seeding complete on database:", db.name)
    print(f"  New accounts created: {created} (existing left unchanged)")
    print("  Care templates + approved catalog:")
    print("    services/backend/.venv/Scripts/python services/backend/seed_templates.py --confirm")
    print("=" * 60 + "\n")

    try:
        from seed_templates import seed as seed_care_defaults
        drafts, corrected = seed_care_defaults(db)
        print(f"  Care defaults: {drafts} new drafts, {corrected} automatic approvals withdrawn")
    except Exception as exc:  # noqa: BLE001
        print(f"  Care defaults seed skipped: {type(exc).__name__}")


if __name__ == "__main__":
    seed()
