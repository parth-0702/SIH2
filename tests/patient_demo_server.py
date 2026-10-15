"""Local-only synthetic patient account for reviewing the Android UI.

Run from the repository root after installing tests/patient_requirements.txt.
Data lives in memory and disappears when this process stops. Never deploy this.
"""
import os
import sys
import uuid
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".test_deps"))
sys.path.insert(0, str(ROOT / "services" / "backend"))
os.environ["ENVIRONMENT"] = "development"
os.environ["SECRET_KEY"] = "local-synthetic-demo-only-secret-key-2026"
os.environ["MONGODB_URI"] = ""
os.environ.update({"RAG_ENABLED": "false", "GEMINI_API_KEY": "", "SMTP_HOST": "", "SENDGRID_API_KEY": "", "NOTIFICATIONS_ENABLED": "false"})

import bcrypt
import mongomock
from app import app
from db import init_db, set_test_db

EMAIL = "try@gmail.com"
PASSWORD = "12345678"
PATIENT_ID = "synthetic-demo-patient"
CASE_ID = "synthetic-demo-reviewed-case"
NOW = dt.datetime.now(dt.timezone.utc)


def iso(days=0):
    return (NOW + dt.timedelta(days=days)).isoformat()


def seed():
    db = mongomock.MongoClient().netrascreen_demo
    set_test_db(db)
    init_db(db)
    db.users.insert_many([
        {"id": 1001, "username": EMAIL, "patient_email": EMAIL, "patient_id": PATIENT_ID,
         "name": "Demo Patient (sample)", "role": "patient", "activated_at": iso(-2),
         "password": bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt()).decode()},
        {"id": 1002, "username": "demo-doctor", "name": "Dr Demo (sample)",
         "place_name": "Demo Clinic", "role": "doctor", "password": ""},
    ])
    db.patients.insert_one({"id": PATIENT_ID, "created_at": iso(-30)})
    db.cases.insert_one({
        "id": CASE_ID, "patient_id": PATIENT_ID, "patient_name": "Demo Patient (sample)",
        "patient_email": EMAIL, "patient_email_consent": True,
        "assigned_doctor_id": 1002, "status": "Reviewed", "ai_grade": 0,
        "doctor_grade": 0, "doctor_note": "Synthetic example for app preview only.",
        "referral_note": "No sample referral entered.", "submitted_at": iso(-14),
        "reviewed_at": iso(-13), "care_plan_version": 1,
    })
    db.care_plans.insert_one({
        "id": str(uuid.uuid4()), "case_id": CASE_ID, "version": 1,
        "author_id": 1002, "created_at": iso(-13),
        "plan": {"clinical_findings": "Sample plan for interface review only.",
                 "follow_up_date": (NOW + dt.timedelta(days=30)).date().isoformat(),
                 "follow_up_interval": "About one month (sample)",
                 "activity_clearance": "approved", "approved_activities": ["chair stand", "walking"],
                 "activity_restrictions": "Sample approval. Do not use as medical advice.",
                 "step_goal": 3000, "nutrition_guidance": "Sample guidance for preview only.",
                 "glucose_instructions": "Sample monitoring note for preview only."},
    })
    samples = [
        ("glucose", {"value": 118, "unit": "mg/dL", "context": "fasting"}, -3),
        ("glucose", {"value": 112, "unit": "mg/dL", "context": "fasting"}, -2),
        ("glucose", {"value": 109, "unit": "mg/dL", "context": "fasting"}, -1),
        ("hba1c", {"value": 6.9, "unit": "%", "lab": "Demo lab"}, -60),
        ("hba1c", {"value": 6.7, "unit": "%", "lab": "Demo lab"}, -10),
        ("meal", {"meal_type": "lunch", "items": ["1 roti", "1 bowl dal"]}, -1),
        ("steps", {"count": 2360, "source": "manual"}, -2),
        ("steps", {"count": 3100, "source": "manual"}, -1),
        ("exercise", {"movement": "chair stand", "source": "on_device_pose",
                      "repetitions": 5, "duration_seconds": 45}, -1),
    ]
    for index, (kind, fields, days) in enumerate(samples):
        db.patient_entries.insert_one({"id": str(uuid.uuid4()), "patient_id": PATIENT_ID,
            "kind": kind, "client_id": f"sample-{index}", "recorded_at": iso(days),
            "created_at": iso(days), "updated_at": iso(days), "history": [],
            "notes": "Synthetic example", **fields})
    return db


if __name__ == "__main__":
    seed()
    print("LOCAL SYNTHETIC DEMO ONLY", flush=True)
    print(f"Email: {EMAIL}  Password: {PASSWORD}", flush=True)
    app.run(host="127.0.0.1", port=int(os.getenv("PATIENT_DEMO_PORT", "5001")), debug=False, use_reloader=False)
