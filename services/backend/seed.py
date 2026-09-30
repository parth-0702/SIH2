"""
seed.py — Populate MongoDB Atlas with standard demo/competition accounts.
Run explicitly when desired: python seed.py
Preserves stable integer IDs and updates credentials idempotently.
"""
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
]

DOCTORS = [
    {
        "id": 4,
        "name": "Dr. Arjun Rao",
        "username": "arjun.doc",
        "password": "Netra@Doc1",
        "place_name": "Hyderabad District Hospital",
        "latitude": 17.3850,
        "longitude": 78.4867,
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
        "longitude": 79.5941,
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
        "longitude": 79.2671,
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
        "longitude": 79.1288,
        "city": "Karimnagar",
        "region": "Telangana",
        "specialty": "Ophthalmology",
        "contact_phone": "+91 9876543223",
    },
]


def seed():
    init_db()
    db = get_db()

    print("\n" + "=" * 60)
    print("  NETRA-SCREEN DEMO CREDENTIALS (MONGODB ATLAS)")
    print("=" * 60)

    print("\n  HEALTH WORKERS")
    print("  " + "-" * 40)
    for u in HEALTH_WORKERS:
        hashed = bcrypt.hashpw(u["password"].encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        doc = dict(u)
        doc["password"] = hashed
        doc["role"] = "health_worker"
        doc["created_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()

        db.users.update_one(
            {"username": u["username"]},
            {"$set": doc},
            upsert=True,
        )
        print(f"  ID       : {u['id']}")
        print(f"  Name     : {u['name']}")
        print(f"  Username : {u['username']}")
        print(f"  Password : {u['password']}")
        print(f"  Place    : {u['place_name']}")
        print()

    print("  DOCTORS")
    print("  " + "-" * 40)
    for u in DOCTORS:
        hashed = bcrypt.hashpw(u["password"].encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        doc = dict(u)
        doc["password"] = hashed
        doc["role"] = "doctor"
        doc["created_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()

        db.users.update_one(
            {"username": u["username"]},
            {"$set": doc},
            upsert=True,
        )
        print(f"  ID       : {u['id']}")
        print(f"  Name     : {u['name']}")
        print(f"  Username : {u['username']}")
        print(f"  Password : {u['password']}")
        print(f"  Place    : {u['place_name']}")
        print()

    print("=" * 60)
    print("  Seeding complete on database:", db.name)
    print("=" * 60 + "\n")


if __name__ == "__main__":
    seed()
