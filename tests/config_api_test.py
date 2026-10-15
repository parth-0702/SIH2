"""Role, lifecycle, ETag, and server-enforced patient configuration tests."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".test_deps"))
sys.path.insert(0, str(ROOT / "services" / "backend"))
os.environ["ENVIRONMENT"] = "development"
os.environ["SECRET_KEY"] = "config-test-only-secret-key-32-bytes"
os.environ["MONGODB_URI"] = ""

import mongomock
from app import app
from auth import make_token
from db import init_db, set_test_db


class ConfigApiTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().config_api_test
        set_test_db(self.db)
        init_db(self.db)
        self.db.users.insert_many([
            {"id": 1, "username": "doctor", "role": "doctor", "name": "Doctor"},
            {"id": 2, "username": "patient", "role": "patient", "patient_id": "p-1",
             "patient_email": "p@example.com", "activated_at": "2026-01-01", "name": "Patient"},
            {"id": 3, "username": "other", "role": "doctor", "name": "Other Doctor"},
            {"id": 99, "username": "admin", "role": "admin", "name": "Admin"},
            {"id": 5, "username": "worker", "role": "health_worker", "name": "Worker"},
        ])
        self.db.cases.insert_one({"id": "c-1", "patient_id": "p-1", "assigned_doctor_id": 1,
            "health_worker_id": 5,
            "status": "Reviewed", "doctor_grade": 2, "ai_grade": 0,
            "submitted_at": "2026-01-01T00:00:00+00:00"})
        self.db.care_plans.insert_one({"case_id": "c-1", "version": 1,
            "plan": {"activity_clearance": "approved", "approved_activities": ["chair stand"]}})
        self.client = app.test_client()
        self.patient = {"Authorization": f"Bearer {make_token(2, 'patient')}"}
        self.doctor = {"Authorization": f"Bearer {make_token(1, 'doctor')}"}
        self.other = {"Authorization": f"Bearer {make_token(3, 'doctor')}"}
        self.admin = {"Authorization": f"Bearer {make_token(99, 'admin')}"}
        self.worker = {"Authorization": f"Bearer {make_token(5, 'health_worker')}"}

    def tearDown(self):
        set_test_db(None)

    def create_grade(self, config=None):
        return self.client.post("/api/v1/admin/templates", headers=self.admin, json={
            "key": "grade_2_default", "scope": "grade", "grade": 2,
            "config": config or {"schema_version": 1, "features": {"exercise": False}}})

    def test_template_lifecycle_validation_and_audit(self):
        preview = self.client.post("/api/v1/admin/templates/validate-draft", headers=self.admin,
            json={"key": "grade_2_default", "scope": "grade", "grade": 2,
                  "config": {"schema_version": 1, "unknown": True}})
        self.assertEqual(preview.status_code, 200)
        self.assertFalse(preview.json["valid"])
        self.assertIn("config", preview.json["fields"])
        invalid = self.create_grade({"schema_version": 1, "monitoring": {"glucose_frequency": {"per_day": 13}}})
        self.assertEqual(invalid.status_code, 422)
        self.assertIn("monitoring.glucose_frequency.per_day", invalid.json["fields"])
        made = self.create_grade()
        self.assertEqual(made.status_code, 201, made.json)
        self.assertEqual(made.json["status"], "draft")
        self.assertFalse(made.json["clinically_validated"])
        self.assertEqual(self.client.post("/api/v1/admin/templates/grade_2_default/1/validate",
            headers=self.admin, json={"source": ""}).status_code, 422)
        self.assertEqual(self.client.post("/api/v1/admin/templates/grade_2_default/1/validate",
            headers=self.admin, json={"source": "Clinic review record 1"}).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/admin/templates/grade_2_default/1/activate",
            headers=self.admin).status_code, 200)
        revised = self.client.put("/api/v1/admin/templates/grade_2_default", headers=self.admin,
            json={"config": {"schema_version": 1, "ui": {"hidden_tabs": ["activity"]}}})
        self.assertEqual(revised.status_code, 201, revised.json)
        self.assertEqual(revised.json["version"], 2)
        self.assertEqual(self.db.care_templates.find_one({"key": "grade_2_default", "version": 1})["status"], "active")
        # Unvalidated drafts cannot be activated (defense in depth with the admin UI gate).
        self.assertEqual(self.client.post("/api/v1/admin/templates/grade_2_default/2/activate",
            headers=self.admin).status_code, 409)
        self.assertEqual(self.client.post("/api/v1/admin/templates/grade_2_default/2/validate",
            headers=self.admin, json={"source": "Clinic review record 2"}).status_code, 200)
        self.client.post("/api/v1/admin/templates/grade_2_default/2/activate", headers=self.admin)
        self.assertEqual(self.db.care_templates.find_one({"key": "grade_2_default", "version": 1})["status"], "retired")
        self.assertEqual(self.db.care_templates.count_documents({"key": "grade_2_default", "status": "active"}), 1)
        self.assertGreaterEqual(self.db.config_audit.count_documents({}), 4)
        self.assertEqual(self.client.post("/api/v1/admin/templates/grade_2_default/2/activate",
            headers=self.doctor).status_code, 403)

    def test_doctor_template_preview_requires_validated_active(self):
        # Unvalidated active must not surface as usable doctor prefill.
        self.db.care_templates.insert_one({
            "id": "unvalidated-g3", "key": "guide_unvalidated_g3", "scope": "grade", "grade": 3,
            "version": 1, "status": "active", "clinically_validated": False, "source": "",
            "config": {"schema_version": 1, "features": {"exercise": True}},
        })
        pending = self.client.get("/api/v1/doctor/templates/preview?grade=3", headers=self.doctor)
        self.assertEqual(pending.status_code, 200, pending.json)
        self.assertIsNone(pending.json["template"])
        self.assertFalse(pending.json["clinically_validated"])
        self.assertIn("No clinically validated care-plan template", pending.json["notice"])

        self.create_grade({"schema_version": 1, "features": {"exercise": True, "steps": True}})
        # create_grade writes grade_2_default — also seed a validated grade 3.
        self.client.post("/api/v1/admin/templates", headers=self.admin, json={
            "key": "grade_3_default", "scope": "grade", "grade": 3,
            "config": {"schema_version": 1, "features": {"exercise": True, "steps": True}}})
        self.assertEqual(self.client.post("/api/v1/admin/templates/grade_3_default/1/validate",
            headers=self.admin, json={"source": "SIH demo clinical review"}).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/admin/templates/grade_3_default/1/activate",
            headers=self.admin).status_code, 200)
        ok = self.client.get("/api/v1/doctor/templates/preview?grade=3", headers=self.doctor)
        self.assertEqual(ok.status_code, 200, ok.json)
        self.assertTrue(ok.json["clinically_validated"])
        self.assertIsNone(ok.json["notice"])
        self.assertEqual(ok.json["template"]["key"], "grade_3_default")
        self.assertTrue(ok.json["template"]["config"]["features"]["exercise"])

    def test_patient_etag_profile_and_doctor_ownership(self):
        first = self.client.get("/api/v1/patient/config", headers=self.patient)
        self.assertEqual(first.status_code, 200, first.json)
        self.assertEqual(first.headers["Cache-Control"], "private, no-store")
        same = self.client.get("/api/v1/patient/config", headers={**self.patient, "If-None-Match": first.headers["ETag"]})
        self.assertEqual(same.status_code, 304)
        self.assertEqual(self.client.put("/api/v1/patient/profile", headers=self.patient,
            json={"treatment_type": "insulin"}).status_code, 403)
        self.assertEqual(self.client.put("/api/v1/patient/profile", headers=self.patient,
            json={"literacy_support": True}).status_code, 403)
        updated = self.client.put("/api/v1/patient/profile", headers=self.patient,
            json={"preferred_language": "gu", "text_scale": 1.3, "simplified_mode": True})
        self.assertEqual(updated.status_code, 200, updated.json)
        changed = self.client.get("/api/v1/patient/config", headers=self.patient)
        self.assertNotEqual(first.json["config_version"], changed.json["config_version"])
        self.assertEqual(self.client.put("/api/v1/doctor/patients/p-1/profile", headers=self.other,
            json={"treatment_type": "insulin"}).status_code, 404)
        self.assertEqual(self.client.put("/api/v1/doctor/patients/p-1/profile", headers=self.doctor,
            json={"treatment_type": "insulin", "literacy_support": True}).status_code, 200)
        self.assertTrue(self.client.get("/api/v1/patient/config", headers=self.patient).json[
            "config"]["profile"]["literacy_support"])
        self.assertEqual(self.client.get("/api/v1/doctor/patients/p-1/summary", headers=self.other).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/doctor/patients/p-1/summary", headers=self.doctor).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/health-worker/patients/p-1/summary", headers=self.worker).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/admin/templates", headers=self.patient).status_code, 403)

    def test_message_catalog_version_and_review_gate(self):
        pending = self.client.put("/api/v1/admin/catalog/hi/contact_care_team", headers=self.admin,
            json={"text": "Pending reviewed translation", "needs_review": True, "source": ""})
        self.assertEqual(pending.status_code, 201)
        self.assertNotIn("contact_care_team", self.client.get(
            "/api/v1/patient/catalog?language=hi", headers=self.patient).json["messages"])
        self.assertEqual(self.client.put("/api/v1/admin/catalog/hi/contact_care_team", headers=self.admin,
            json={"text": "Reviewed translation", "needs_review": False, "source": ""}).status_code, 422)
        reviewed = self.client.put("/api/v1/admin/catalog/hi/contact_care_team", headers=self.admin,
            json={"text": "Reviewed translation", "needs_review": False, "source": "Clinic review record"})
        self.assertEqual(reviewed.status_code, 201)
        self.assertEqual(reviewed.json["version"], 2)
        self.assertEqual(self.client.get("/api/v1/patient/catalog?language=hi",
            headers=self.patient).json["messages"]["contact_care_team"], "Reviewed translation")

    def test_template_change_reaches_patient_and_blocks_exercise(self):
        before = self.client.get("/api/v1/patient/config", headers=self.patient).json
        self.create_grade()
        self.client.post("/api/v1/admin/templates/grade_2_default/1/validate", headers=self.admin,
            json={"source": "Clinic review record 1"})
        self.client.post("/api/v1/admin/templates/grade_2_default/1/activate", headers=self.admin)
        after = self.client.get("/api/v1/patient/config", headers=self.patient).json
        self.assertNotEqual(before["config_version"], after["config_version"])
        self.assertFalse(after["config"]["features"]["exercise"])
        exercise = {"client_id": "exercise-1", "recorded_at": "2026-01-01T12:00:00+00:00",
            "movement": "chair stand", "repetitions": 3, "duration_seconds": 40,
            "source": "on_device_pose"}
        self.assertEqual(self.client.post("/api/v1/patient/entries/exercise",
            headers=self.patient, json=exercise).status_code, 403)


if __name__ == "__main__":
    unittest.main()
