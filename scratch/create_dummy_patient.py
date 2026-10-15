import requests
import json
from pathlib import Path

BASE = "http://127.0.0.1:5001"
PATIENT_EMAIL = "poza4706@gmail.com"

DOC_CREDENTIALS = {
    "bhavik.doc": "Netra@DocGuj3",
    "rajesh.doc": "Netra@DocGuj1",
    "meera.doc": "Netra@DocGuj2",
    "anita.doc": "Netra@DocGuj4",
    "hiren.doc": "Netra@DocGuj5",
    "vikram.doc": "Netra@DocMum",
    "pooja.doc": "Netra@DocJai",
    "arjun.doc": "Netra@Doc1",
    "sunita.doc": "Netra@Doc2",
    "irfan.doc": "Netra@Doc3",
    "kavitha.doc": "Netra@Doc4",
}

def run():
    print(f"Connecting to {BASE}...")

    # 1. Login as Health Worker
    r = requests.post(f"{BASE}/api/login", json={"username": "kishan.hw", "password": "Netra@HWGuj1", "role": "health_worker"}, timeout=30)
    if r.status_code != 200:
        print("Failed to login as HW:", r.status_code, r.text)
        return
    hw_data = r.json()
    hw_token = hw_data["token"]
    print(f"[OK] Logged in as HW: {hw_data['name']}")

    # 2. Geocode Rajkot
    r = requests.get(f"{BASE}/api/hw/geocode", params={"q": "Rajkot"}, headers={"Authorization": f"Bearer {hw_token}"}, timeout=30)
    geo = r.json()
    if not geo.get("results"):
        print("Geocode failed:", geo)
        return
    place = geo["results"][0]
    print(f"[OK] Place verified: {place['display_name'][:40]}... token: {place['token'][:10]}...")

    # 3. Read image
    img_path = Path("docs/audit-assets/referable-original.png")
    if not img_path.exists():
        print("Test image not found at", img_path)
        return
    img_bytes = img_path.read_bytes()

    # 4. Submit case
    form_data = {
        "patient_name": "Parth Demo Patient",
        "patient_mobile": "9876543210",
        "patient_place": place["display_name"],
        "place_token": place["token"],
        "patient_age": "45",
        "diabetes_duration": "5",
        "consent": "true",
        "patient_email": PATIENT_EMAIL,
        "patient_email_consent": "true",
    }
    files = {
        "photo": ("referable.png", img_bytes, "image/png")
    }
    print("Submitting case with patient email:", PATIENT_EMAIL, "...")
    r = requests.post(f"{BASE}/api/hw/submit", data=form_data, files=files, headers={"Authorization": f"Bearer {hw_token}"}, timeout=60)
    if r.status_code != 201:
        print("Failed to submit case:", r.status_code, r.text)
        return
    case = r.json()
    case_id = case["id"]
    assigned_doc_id = case["assigned_doctor_id"]
    assigned_doc_name = case.get("assigned_doctor_name", "Unknown")
    print(f"[OK] Case created: {case_id}")
    print(f"[OK] Assigned Doctor: {assigned_doc_name} (ID: {assigned_doc_id})")

    # 5. Fetch doctors to find doctor's username
    r = requests.get(f"{BASE}/api/hw/doctors", headers={"Authorization": f"Bearer {hw_token}"}, timeout=30)
    docs = r.json()
    assigned_doc_username = None
    for d in docs:
        if d.get("id") == assigned_doc_id:
            assigned_doc_username = d.get("username")
            break

    # If username not returned in public doctor profile, try to find by matching credentials
    doc_token = None
    if assigned_doc_username and assigned_doc_username in DOC_CREDENTIALS:
        pw = DOC_CREDENTIALS[assigned_doc_username]
        r = requests.post(f"{BASE}/api/login", json={"username": assigned_doc_username, "password": pw, "role": "doctor"}, timeout=30)
        if r.status_code == 200:
            doc_token = r.json()["token"]
            print(f"[OK] Logged in as assigned doctor {assigned_doc_username}")
    
    if not doc_token:
        # Try logging in as each known doctor until we find the one that owns the case
        for u, p in DOC_CREDENTIALS.items():
            r = requests.post(f"{BASE}/api/login", json={"username": u, "password": p, "role": "doctor"}, timeout=15)
            if r.status_code == 200 and r.json().get("id") == assigned_doc_id:
                doc_token = r.json()["token"]
                assigned_doc_username = u
                print(f"[OK] Logged in as assigned doctor {u}")
                break

    if not doc_token:
        print(f"Could not login as doctor with ID {assigned_doc_id}")
        return

    # 6. Doctor reviews and finalizes the care plan
    review_payload = {
        "action": "review",
        "doctor_grade": 1,
        "doctor_note": "Mild Non-Proliferative Retinopathy identified. Recommended lifestyle changes and periodic glucose monitoring.",
        "care_plan": {
            "clinical_findings": "Mild NPDR signs visible. No macular edema.",
            "follow_up_interval": "6 months",
            "activity_clearance": "approved",
            "approved_activities": ["walking", "chair stand"],
            "activity_restrictions": "Avoid heavy strain.",
            "step_goal": 5000,
            "nutrition_guidance": "Balanced low-glycemic meals, consistent hydration.",
            "glucose_instructions": "Monitor fasting and post-prandial glucose weekly."
        }
    }
    print(f"Doctor finalizing case {case_id}...")
    r = requests.post(f"{BASE}/api/doc/cases/{case_id}/review", json=review_payload, headers={"Authorization": f"Bearer {doc_token}"}, timeout=30)
    if r.status_code != 200:
        print("Doctor review failed:", r.status_code, r.text)
        return

    res = r.json()
    invitation_status = res.get("invitation_status")
    print("=" * 60)
    print("REVIEW RESULT:")
    print("Case ID:", case_id)
    print("Doctor Grade:", res.get("doctor_grade"))
    print("Invitation Status:", invitation_status)
    print("=" * 60)

    if invitation_status == "sent":
        print("\nSUCCESS! The email has been dispatched via SendGrid to", PATIENT_EMAIL)
    elif invitation_status == "delivery_not_configured":
        print("\nNOTE: Render returned 'delivery_not_configured'.")
        print("This means the SendGrid environment variables (SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, SMTP_FROM, PATIENT_APP_LINK) are not yet configured in the Render Dashboard.")
    elif invitation_status == "failed":
        print("\nNOTE: Render returned 'failed'.")
        print("SendGrid attempted to send but threw an exception (check API key validity or verified sender email).")
    else:
        print(f"Status: {invitation_status}")

if __name__ == "__main__":
    run()
