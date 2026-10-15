"""
seed.py — Populate MongoDB with standard demo/competition accounts.
Uses MONGODB_URI from the environment (prefer a local mongodb:// URI).

Run explicitly when desired:
  services/backend/.venv/Scripts/python services/backend/seed.py

Preserves stable integer IDs. Re-runs are idempotent: existing usernames are
left unchanged (no duplicates, no password rewrites).

Admin account (login username `admin`, id 99):
  ADMIN_PASSWORD or SEED_ADMIN_PASSWORD (default Netra@Admin1 for explicit seed runs)
  ADMIN_EMAIL — optional contact email stored on the user document (not the login name)

Startup path: ensure_admin_from_env() creates the admin only when ADMIN_PASSWORD
or SEED_ADMIN_PASSWORD is set; it never prints the password.

After seeding, import unvalidated care-template drafts as the admin actor:
  services/backend/.venv/Scripts/python services/backend/seed_templates.py --actor-id 99 --confirm
"""
import os
import sys
import datetime
from pathlib import Path
import bcrypt

sys.path.insert(0, str(Path(__file__).parent))

from db import init_db, get_db

DEFAULT_ADMIN_PASSWORD = "Netra@Admin1"
ADMIN_USERNAME = "admin"
ADMIN_ID = 99

HEALTH_WORKERS = [
    {
        "id": 1,
        "name": "Priya Sharma",
        "username": "priya.hw",
        "password": "Netra@HW1",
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
        "password": "Netra@HW2",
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
        "password": "Netra@HW3",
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
        "password": "Netra@HWGuj1",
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
        "password": "Netra@HWGuj2",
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
        "password": "Netra@DocGuj1",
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
        "password": "Netra@DocGuj2",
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
        "password": "Netra@DocGuj3",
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
        "password": "Netra@DocGuj4",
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
        "password": "Netra@DocGuj5",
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
        "password": "Netra@Doc1",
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
        "password": "Netra@Doc2",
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
        "password": "Netra@Doc3",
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
        "password": "Netra@Doc4",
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
        "password": "Netra@DocMum",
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
        "password": "Netra@DocJai",
        "place_name": "SMS Medical College Eye Centre, Jaipur",
        "latitude": 26.8917,
        "longitude": 75.8159,   # Jaipur, Rajasthan
        "city": "Jaipur",
        "region": "Rajasthan",
        "specialty": "Retina & Cornea Specialist",
        "contact_phone": "+91 9876543236",
    },
]

def _admin_password(*, require_env: bool = False) -> str | None:
    """Resolve admin password. Startup seeding requires an env password; seed.py may default."""
    password = (os.getenv("ADMIN_PASSWORD") or os.getenv("SEED_ADMIN_PASSWORD") or "").strip()
    if password:
        return password
    if require_env:
        return None
    return DEFAULT_ADMIN_PASSWORD


def _admin_accounts():
    """Admin login is named `admin` (same convention as priya.hw / arjun.doc); id 99."""
    password = _admin_password(require_env=False) or DEFAULT_ADMIN_PASSWORD
    email = (os.getenv("ADMIN_EMAIL") or "").strip()
    doc = {
        "id": ADMIN_ID,
        "name": "Netra Admin",
        "username": ADMIN_USERNAME,
        "password": password,
        "place_name": "Netra-Screen Operations",
        "latitude": 23.0225,
        "longitude": 72.5714,
        "city": "Ahmedabad",
        "region": "Gujarat",
        "specialty": "Platform Administration",
        "contact_phone": "+91 9876543299",
    }
    if email:
        doc["email"] = email
    return [doc]


def ensure_admin_from_env(db=None):
    """
    Idempotent admin create for startup. Requires ADMIN_PASSWORD or SEED_ADMIN_PASSWORD.
    Never prints the password. Skips quietly when the password env is unset or the user exists.
    Refuses MongoDB Atlas unless ALLOW_ATLAS_SEED=1 (same guard as seed()).
    """
    password = _admin_password(require_env=True)
    if not password:
        return False
    uri = (os.getenv("MONGODB_URI") or "").strip().lower()
    allow = (os.getenv("ALLOW_ATLAS_SEED") or "").strip().lower() in ("1", "true", "yes")
    atlas_scheme = "mongodb+" + "srv" + "://"
    if uri.startswith(atlas_scheme) and not allow:
        print("  Skipping admin env seed on Atlas (set ALLOW_ATLAS_SEED=1 to override).")
        return False
    if db is None:
        db = get_db()
    existing = db.users.find_one({"username": ADMIN_USERNAME}) or db.users.find_one({"id": ADMIN_ID})
    if existing:
        return False
    account = _admin_accounts()[0]
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    doc = dict(account)
    doc["password"] = hashed
    doc["role"] = "admin"
    doc["created_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    db.users.insert_one(doc)
    print(f"  Created admin user '{ADMIN_USERNAME}' (id={ADMIN_ID}); password not logged.")
    return True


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


def _ensure_user(db, user, role, *, log_password: bool = True):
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
    if log_password:
        print(f"  Password : {user['password']}")
    else:
        print("  Password : (not logged)")
    print(f"  Place    : {user['place_name']}")
    if user.get("email"):
        print(f"  Email    : {user['email']}")
    print()
    return True


def seed():
    _refuse_atlas_seed()
    init_db()
    db = get_db()

    print("\n" + "=" * 60)
    print("  NETRA-SCREEN DEMO CREDENTIALS (MONGODB)")
    print("=" * 60)

    created = 0
    print("\n  HEALTH WORKERS")
    print("  " + "-" * 40)
    for u in HEALTH_WORKERS:
        if _ensure_user(db, u, "health_worker"):
            created += 1

    print("\n  DOCTORS")
    print("  " + "-" * 40)
    for u in DOCTORS:
        if _ensure_user(db, u, "doctor"):
            created += 1

    print("\n  ADMINISTRATORS")
    print("  " + "-" * 40)
    for u in _admin_accounts():
        if _ensure_user(db, u, "admin", log_password=False):
            created += 1

    print("=" * 60)
    print("  Seeding complete on database:", db.name)
    print(f"  New accounts created: {created} (existing left unchanged)")
    print("  Care templates (admin actor 99):")
    print("    services/backend/.venv/Scripts/python services/backend/seed_templates.py --actor-id 99 --confirm")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    seed()
