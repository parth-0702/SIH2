"""Patient/doctor config routes and catalog gates (admin HTTP surface removed)."""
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
from seed_templates import seed as seed_care_defaults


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
        self.worker = {"Authorization": f"Bearer {make_token(5, 'health_worker')}"}

    def tearDown(self):
        set_test_db(None)

    def test_appointment_is_owned_by_assigned_doctor_and_visible_in_patient_app(self):
        path = "/api/doc/cases/c-1/appointment"
        self.db.care_plans.update_one({"case_id": "c-1"}, {"$set": {"plan.follow_up_date": "2027-01-04"}})
        legacy = self.client.get("/api/v1/patient/cases", headers=self.patient).json["cases"][0]
        self.assertEqual(legacy["next_appointment"], {"date": "2027-01-04", "notes": ""})
        appointment = {"date": "2027-01-12", "notes": "Bring your previous eye report.\nAsk for the retina clinic."}
        self.assertEqual(self.client.put(path, headers=self.other, json=appointment).status_code, 404)
        self.assertEqual(self.client.put(path, headers=self.worker, json=appointment).status_code, 403)
        self.assertEqual(self.client.put(path, headers=self.doctor, json={**appointment, "date": "2027-02-30"}).status_code, 400)
        result = self.client.put(path, headers=self.doctor, json=appointment)
        self.assertEqual(result.status_code, 200, result.json)
        self.assertEqual(result.json, appointment)
        cases = self.client.get("/api/v1/patient/cases", headers=self.patient).json["cases"]
        self.assertEqual(cases[0]["next_appointment"], appointment)
        config = self.client.get("/api/v1/patient/config", headers=self.patient).json["config"]
        self.assertEqual(config["doctor_plan"]["follow_up_date"], appointment["date"])
        self.assertEqual(self.db.care_plans.count_documents({"case_id": "c-1"}), 1)

    def test_admin_operations_are_limited_to_staff_and_routing(self):
        from routing import nearest_referral_facility, referral_directory
        self.db.users.insert_one({"id": 7, "role": "admin", "username": "admin"})
        admin = {"Authorization": f"Bearer {make_token(7, 'admin')}"}
        path = "/api/admin/operations"
        route = "/api/admin/referrals"
        for headers in (self.patient, self.doctor, self.worker):
            self.assertEqual(self.client.get(path, headers=headers).status_code, 403)
            self.assertEqual(self.client.post(route, json={}, headers=headers).status_code, 403)
        data = self.client.get(path, headers=admin).json
        self.assertEqual({staff["id"] for staff in data["staff"]}, {1, 3, 5})
        self.assertNotIn("p@example.com", str(data))
        site = data["facilities"][0]
        case = {"patient_latitude": site["latitude"], "patient_longitude": site["longitude"]}
        for bad in ({"osm": site["osm"], "active": "false"}, {"osm": "unknown", "active": True}):
            self.assertEqual(self.client.post(route, headers=admin, json=bad).status_code, 400)
        for active in (False, True):
            self.assertEqual(self.client.post(route, headers=admin,
                json={"osm": site["osm"], "active": active}).status_code, 200)
            nearest = nearest_referral_facility(case, referral_directory(self.db))
            self.assertEqual(nearest["facility"] == site["name"], active)
        for staff_id in (2, 7, 1):
            response = self.client.post(f"/api/admin/staff/{staff_id}/sign-out", headers=admin, json={})
            self.assertEqual(response.status_code, 200 if staff_id == 1 else 404)
        self.assertEqual(self.client.get("/api/me", headers=self.doctor).status_code, 401)
        self.assertEqual(self.client.get("/api/me", headers=self.worker).status_code, 200)
        self.assertEqual(self.db.config_audit.count_documents({"actor_id": 7}), 3)

    def test_admin_http_surface_removed(self):
        for path in (
            "/api/v1/admin/templates",
            "/api/v1/admin/catalog",
            "/api/v1/admin/config-audit",
            "/api/v1/admin/templates/preview-resolved?grade=2&treatment_type=unspecified",
        ):
            self.assertEqual(self.client.get(path, headers=self.doctor).status_code, 404)

    def test_seed_does_not_claim_clinical_approval(self):
        created, corrected = seed_care_defaults(self.db, actor_id=0)
        self.assertGreaterEqual(created + corrected, 1)
        preview = self.client.get("/api/v1/doctor/templates/preview?grade=2", headers=self.doctor)
        self.assertEqual(preview.status_code, 200, preview.json)
        self.assertFalse(preview.json["clinically_validated"])
        self.assertIsNone(preview.json["template"])
        self.db.care_templates.update_one({"key": "grade_2_default"}, {"$set": {
            "status": "active", "clinically_validated": True, "validated_by": 1, "source": "reviewed fixture"}})
        seed_care_defaults(self.db)
        preview = self.client.get("/api/v1/doctor/templates/preview?grade=2", headers=self.doctor)
        self.assertTrue(preview.json["clinically_validated"])
        self.assertIsNone(preview.json["notice"])
        self.assertEqual(preview.json["template"]["key"], "grade_2_default")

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
            json={"preferred_language": "te", "text_scale": 1.3, "simplified_mode": True})
        self.assertEqual(updated.status_code, 200, updated.json)
        changed = self.client.get("/api/v1/patient/config", headers=self.patient)
        self.assertEqual(changed.json["config"]["profile"]["preferred_language"], "te")
        self.assertNotEqual(first.json["config_version"], changed.json["config_version"])
        self.assertEqual(self.client.put("/api/v1/doctor/patients/p-1/profile", headers=self.other,
            json={"treatment_type": "insulin"}).status_code, 404)
        self.assertEqual(self.client.put("/api/v1/doctor/patients/p-1/profile", headers=self.doctor,
            json={"treatment_type": "insulin", "literacy_support": True}).status_code, 200)
        self.assertTrue(self.client.get("/api/v1/patient/config", headers=self.patient).json[
            "config"]["profile"]["literacy_support"])
        self.assertEqual(self.client.get("/api/v1/doctor/patients/p-1/summary", headers=self.other).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/doctor/patients/p-1/summary", headers=self.doctor).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/doctor/patients/p-1/summary", headers=self.worker).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/health-worker/patients/p-1/summary", headers=self.worker).status_code, 404)

    def test_message_catalog_version_and_review_gate(self):
        telugu = self.client.get("/api/v1/patient/catalog?language=te", headers=self.patient)
        self.assertEqual(telugu.status_code, 200)
        self.assertEqual(telugu.json["fallback_language"], "en")
        # Unapproved messages are hidden from patients (insert directly; no admin HTTP).
        self.db.message_catalog.insert_one({
            "language": "hi", "key": "contact_care_team", "version": 1,
            "text": "Pending reviewed translation", "needs_review": True,
            "created_by": 0, "created_at": "2026-01-01T00:00:00+00:00",
        })
        self.assertNotIn("contact_care_team", self.client.get(
            "/api/v1/patient/catalog?language=hi", headers=self.patient).json["messages"])
        self.db.message_catalog.insert_one({
            "language": "hi", "key": "contact_care_team", "version": 2,
            "text": "Reviewed translation", "needs_review": False,
            "source": "Clinic review record",
            "created_by": 0, "created_at": "2026-01-02T00:00:00+00:00",
        })
        self.assertEqual(self.client.get("/api/v1/patient/catalog?language=hi",
            headers=self.patient).json["messages"]["contact_care_team"], "Reviewed translation")

    def test_template_denial_reaches_patient_without_admin_http(self):
        before = self.client.get("/api/v1/patient/config", headers=self.patient).json
        self.db.care_templates.insert_one({
            "id": "g2-deny", "key": "grade_2_default", "scope": "grade", "grade": 2,
            "profile_tag": None, "version": 1, "status": "active",
            "clinically_validated": True, "source": "test",
            "config": {"schema_version": 1, "features": {"exercise": False}},
            "created_by": 0, "created_at": "2026-01-01T00:00:00+00:00",
            "validated_by": 0, "validated_at": "2026-01-01T00:00:00+00:00",
        })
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
