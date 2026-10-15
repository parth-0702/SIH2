"""Synthetic, memory-only doctor workspace for the RAG browser contract test."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))
os.environ.update({"ENVIRONMENT": "development", "MONGODB_URI": "", "RAG_ENABLED": "false",
    "SECRET_KEY": "clinical-rag-browser-only-secret-key", "GEMINI_API_KEY": "synthetic-browser-key",
    "NOTIFICATIONS_ENABLED": "false", "SMTP_HOST": "", "SENDGRID_API_KEY": ""})

import mongomock
from unittest.mock import patch
from personalized_draft_fixture import provider_fixture
from app import app
from auth import make_token
from db import init_db, set_test_db
from flask import jsonify

# Offline browser fixture only; production never installs this provider mock.
provider_patch = patch("care_rag._provider_generate", side_effect=provider_fixture)
provider_patch.start()

db = mongomock.MongoClient().clinical_rag_browser
set_test_db(db)
init_db(db)
db.users.insert_many([
    {"id": 1, "username": "rag-test-doctor", "role": "doctor", "name": "Dr Clinical Test", "place_name": "Synthetic clinic"},
    {"id": 2, "username": "rag-test-worker", "role": "health_worker", "name": "Test Worker", "place_name": "Synthetic clinic"},
])
db.cases.insert_one({"id": "rag-browser-case", "assigned_doctor_id": 1, "health_worker_id": 2,
    "patient_name": "Synthetic RAG Patient", "patient_age": 58, "patient_place": "Test clinic",
    "patient_mobile": "", "ai_grade": 3, "ai_confidence": 0.8, "model_mode": "trained",
    "status": "Pending", "simulated": 1, "urgent": 0, "submitted_at": "2026-10-15T00:00:00+00:00"})


@app.get("/__test/session")
def test_session():
    return jsonify({"token": make_token(1, "doctor")})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5107, debug=False)
