import urllib.request
import json
import ssl

ctx = ssl.create_default_context()
BASE = "https://netrascreen.onrender.com"

def post(url, data, token=None):
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode(),
        headers={
            "Content-Type": "application/json",
            **({"Authorization": f"Bearer {token}"} if token else {})
        }
    )
    with urllib.request.urlopen(req, context=ctx) as resp:
        return resp.status, json.loads(resp.read().decode())

def get(url, token=None):
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}"} if token else {}
    )
    with urllib.request.urlopen(req, context=ctx) as resp:
        return resp.status, json.loads(resp.read().decode())

# 1. Login HW
status, data = post(f"{BASE}/api/login", {"username": "kishan.hw", "password": "Netra@HWGuj1"})
print("HW login:", status, data.get("name"), "token:", bool(data.get("token")))
hw_token = data.get("token")

# 2. Login Doctor
status, doc_data = post(f"{BASE}/api/login", {"username": "bhavik.doc", "password": "Netra@DocGuj3"})
print("Doctor login:", status, doc_data.get("name"), "doc_id:", doc_data.get("id"))
doc_token = doc_data.get("token")
doc_id = doc_data.get("id")

# 3. Check doctors list
status, docs = get(f"{BASE}/api/hw/doctors", token=hw_token)
print("Doctors available:", len(docs) if isinstance(docs, list) else docs)
