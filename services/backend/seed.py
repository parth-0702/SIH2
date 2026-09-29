"""
seed.py — Populate the database with demo accounts.
Run once: python seed.py
Prints all demo usernames and passwords.
"""
import bcrypt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from db import init_db, db

HEALTH_WORKERS = [
    {
        "name": "Priya Sharma",
        "username": "priya.hw",
        "password": "Netra@HW1",
        "place_name": "Anandpur PHC",
        "latitude": 17.3850,
        "longitude": 78.4867,   # Hyderabad area
    },
    {
        "name": "Ravi Kumar",
        "username": "ravi.hw",
        "password": "Netra@HW2",
        "place_name": "Bhavani Village Health Centre",
        "latitude": 18.1124,
        "longitude": 79.0193,   # Warangal area
    },
    {
        "name": "Meena Devi",
        "username": "meena.hw",
        "password": "Netra@HW3",
        "place_name": "Suryapet Primary Centre",
        "latitude": 17.1380,
        "longitude": 79.6210,   # Suryapet area
    },
]

DOCTORS = [
    {
        "name": "Dr. Arjun Rao",
        "username": "arjun.doc",
        "password": "Netra@Doc1",
        "place_name": "Hyderabad District Hospital",
        "latitude": 17.3850,
        "longitude": 78.4867,
    },
    {
        "name": "Dr. Sunita Patel",
        "username": "sunita.doc",
        "password": "Netra@Doc2",
        "place_name": "Warangal Eye Care Centre",
        "latitude": 17.9784,
        "longitude": 79.5941,
    },
    {
        "name": "Dr. Mohammed Irfan",
        "username": "irfan.doc",
        "password": "Netra@Doc3",
        "place_name": "Nalgonda District Eye Hospital",
        "latitude": 17.0575,
        "longitude": 79.2671,
    },
    {
        "name": "Dr. Kavitha Reddy",
        "username": "kavitha.doc",
        "password": "Netra@Doc4",
        "place_name": "Karimnagar Retina Clinic",
        "latitude": 18.4386,
        "longitude": 79.1288,
    },
]


def seed():
    init_db()
    with db() as conn:
        # Repeatable seed: preserve IDs and any existing case ownership.

        print("\n" + "=" * 60)
        print("  NETRA-SCREEN DEMO CREDENTIALS")
        print("=" * 60)

        print("\n  HEALTH WORKERS")
        print("  " + "-" * 40)
        for u in HEALTH_WORKERS:
            hashed = bcrypt.hashpw(u["password"].encode(), bcrypt.gensalt()).decode()
            conn.execute(
                """INSERT INTO users (name, username, password, role, place_name, latitude, longitude)
                   VALUES (?, ?, ?, 'health_worker', ?, ?, ?)
                   ON CONFLICT(username) DO UPDATE SET name=excluded.name, password=excluded.password,
                   place_name=excluded.place_name, latitude=excluded.latitude, longitude=excluded.longitude""",
                (u["name"], u["username"], hashed, u["place_name"], u["latitude"], u["longitude"])
            )
            print(f"  Name     : {u['name']}")
            print(f"  Username : {u['username']}")
            print(f"  Password : {u['password']}")
            print(f"  Place    : {u['place_name']}")
            print()

        print("  DOCTORS")
        print("  " + "-" * 40)
        for u in DOCTORS:
            hashed = bcrypt.hashpw(u["password"].encode(), bcrypt.gensalt()).decode()
            conn.execute(
                """INSERT INTO users (name, username, password, role, place_name, latitude, longitude)
                   VALUES (?, ?, ?, 'doctor', ?, ?, ?)
                   ON CONFLICT(username) DO UPDATE SET name=excluded.name, password=excluded.password,
                   place_name=excluded.place_name, latitude=excluded.latitude, longitude=excluded.longitude""",
                (u["name"], u["username"], hashed, u["place_name"], u["latitude"], u["longitude"])
            )
            print(f"  Name     : {u['name']}")
            print(f"  Username : {u['username']}")
            print(f"  Password : {u['password']}")
            print(f"  Place    : {u['place_name']}")
            print()

        print("=" * 60)
        print("  Seeding complete.")
        print("=" * 60 + "\n")


if __name__ == "__main__":
    seed()
