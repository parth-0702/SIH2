import sys
from pathlib import Path

# Configure public DNS for reliable Atlas SRV resolution
try:
    import dns.resolver
    resolver = dns.resolver.Resolver()
    resolver.nameservers = ["8.8.8.8", "1.1.1.1"]
    dns.resolver.default_resolver = resolver
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "backend"))
import bcrypt
import requests
from db import get_db

NEW_PW = "123456123456"
hashed = bcrypt.hashpw(NEW_PW.encode(), bcrypt.gensalt()).decode()

db = get_db()
res = db.users.update_one(
    {"patient_email": "poza4706@gmail.com", "role": "patient"},
    {"$set": {"password": hashed}}
)
print("Updated count in MongoDB Atlas:", res.modified_count)

for base in ["http://127.0.0.1:5001", "https://netrascreen.onrender.com"]:
    try:
        r = requests.post(f"{base}/api/v1/patient/login", json={"email": "poza4706@gmail.com", "password": NEW_PW}, timeout=15)
        print(f"Test login on {base}: {r.status_code}")
        if r.status_code == 200:
            print("  Logged in successfully! Token received.")
        else:
            print("  Response:", r.text)
    except Exception as e:
        print(f"  Error testing {base}:", e)
