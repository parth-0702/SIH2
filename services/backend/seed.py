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
