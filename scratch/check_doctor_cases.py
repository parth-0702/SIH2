import requests
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from create_dummy_patient import BASE, DOC_CREDENTIALS

for u, p in DOC_CREDENTIALS.items():
    r = requests.post(f"{BASE}/api/login", json={"username": u, "password": p, "role": "doctor"}, timeout=15)
    if r.status_code == 200:
        token = r.json()["token"]
        doc_id = r.json()["id"]
        doc_name = r.json()["name"]
        rc = requests.get(f"{BASE}/api/doc/cases", headers={"Authorization": f"Bearer {token}"}, timeout=15)
        if rc.status_code == 200:
            cases_data = rc.json()
            case_list = cases_data.get("cases", cases_data) if isinstance(cases_data, dict) else cases_data
            print(f"Doctor {doc_name} ({u}) has {len(case_list)} cases:")
            for c in case_list[:5]:
                print("  Case ID:", c.get("id"), "Status:", c.get("status"), "Email:", c.get("patient_email"), "Consent:", c.get("patient_email_consent"))
