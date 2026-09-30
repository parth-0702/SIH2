"""
bootstrap.py — Production database bootstrapping and account initialization.

Usage:
    # 1. Initialize MongoDB Atlas indexes only:
    python bootstrap.py --init-only

    # 2. Seed competition / demo accounts:
    python bootstrap.py --seed-demo

    # 3. Create a custom production doctor or health worker account:
    python bootstrap.py --create-user --username dr.smith --password SecretPassword123 \
        --role doctor --name "Dr. Jane Smith" --place "Metro Eye Institute" \
        --lat 17.385 --lon 78.4867
"""
import sys
import os
import argparse
import datetime
from pathlib import Path
import bcrypt

sys.path.insert(0, str(Path(__file__).parent))

from db import init_db, get_db, get_next_user_id


def bootstrap(init_only: bool, seed_demo: bool, create_user: bool, user_data: dict):
    print("Connecting to MongoDB and initializing indexes...")
    init_db()
    db = get_db()
    print("Database initialized successfully.")

    if init_only:
        print("Indexes verified. No accounts created.")
        return

    if seed_demo:
        from seed import seed
        seed()
        return

    if create_user:
        username = user_data.get("username")
        password = user_data.get("password")
        role = user_data.get("role")
        name = user_data.get("name")
        place = user_data.get("place")
        lat = float(user_data.get("lat", 17.385))
        lon = float(user_data.get("lon", 78.4867))

        if not all([username, password, role, name, place]):
            print("Error: Missing required fields for user creation.")
            sys.exit(1)

        existing = db.users.find_one({"username": username})
        if existing:
            print(f"Error: User with username '{username}' already exists.")
            sys.exit(1)

        user_id = get_next_user_id(db)
        hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

        doc = {
            "id": user_id,
            "username": username,
            "password": hashed,
            "role": role,
            "name": name,
            "place_name": place,
            "latitude": lat,
            "longitude": lon,
            "city": user_data.get("city", ""),
            "region": user_data.get("region", ""),
            "specialty": user_data.get("specialty", ""),
            "contact_phone": user_data.get("contact_phone", ""),
            "created_at": now_iso,
        }
        db.users.insert_one(doc)
        print(f"Created {role} user '{username}' (ID: {user_id}).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Bootstrap Netra-Screen database and accounts.")
    parser.add_argument("--init-only", action="store_true", help="Only verify/create MongoDB indexes")
    parser.add_argument("--seed-demo", action="store_true", help="Seed standard demo/competition accounts")
    parser.add_argument("--create-user", action="store_true", help="Create a single account")
    parser.add_argument("--username", help="Account username")
    parser.add_argument("--password", help="Account password")
    parser.add_argument("--role", choices=["health_worker", "doctor"], help="User role")
    parser.add_argument("--name", help="Full name")
    parser.add_argument("--place", help="Facility / hospital name")
    parser.add_argument("--lat", type=float, default=17.385, help="Latitude")
    parser.add_argument("--lon", type=float, default=78.4867, help="Longitude")
    parser.add_argument("--city", default="", help="City")
    parser.add_argument("--region", default="", help="State / Region")
    parser.add_argument("--specialty", default="", help="Specialty")
    parser.add_argument("--contact-phone", default="", help="Phone number")

    args = parser.parse_args()

    user_info = {
        "username": args.username,
        "password": args.password,
        "role": args.role,
        "name": args.name,
        "place": args.place,
        "lat": args.lat,
        "lon": args.lon,
        "city": args.city,
        "region": args.region,
        "specialty": args.specialty,
        "contact_phone": args.contact_phone,
    }

    bootstrap(
        init_only=args.init_only,
        seed_demo=args.seed_demo,
        create_user=args.create_user,
        user_data=user_info,
    )
