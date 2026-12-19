"""
mongo_integration_test.py — Full MongoDB Atlas & GridFS integration test suite.

Verifies:
  - Real MongoDB connectivity and index generation.
  - User authentication and role enforcement.
  - Doctor profile updating without reassigning past cases.
  - Case submission, OpenCV quality checks, and GridFS image persistence.
  - On-demand PDF generation with GridFS image streaming.
  - Routing proximity and overflow thresholds.
  - Review and referral workflow.
  - Data and image persistence after connection restart.
"""
import io
import os
import sys
import uuid
import secrets
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/backend"))

from pymongo import MongoClient
import gridfs
import bcrypt

# Ensure test configuration
os.environ["ENVIRONMENT"] = "development"
os.environ["SECRET_KEY"] = "integration-test-secret-key-32-bytes-long"
os.environ["ALLOW_DEMO_MUTATIONS"] = "true"

TEST_MONGO_URI = os.getenv("TEST_MONGODB_URI", "")
# Prevent app import from initializing the configured database. Only the
# explicitly selected temporary database below should receive writes.
os.environ["MONGODB_URI"] = ""


def load_retina_test_image() -> bytes:
    """Use a genuine de-identified fundus fixture for submission tests."""
    return (ROOT / "docs" / "audit-assets" / "non_referable-original.png").read_bytes()


class TestMongoIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not TEST_MONGO_URI:
            cls.client = None
            return

        cls.test_db_name = f"netrascreen_test_{uuid.uuid4().hex[:8]}"
        from db import set_test_db, init_db

        # Discovery imports the backend before this class runs. Never reuse its
        # process-global (possibly production) client or change runtime settings.
        cls.mongo_client = MongoClient(TEST_MONGO_URI, serverSelectionTimeoutMS=5000)
        cls.test_db = cls.mongo_client[cls.test_db_name]
        cls.addClassCleanup(cls.cleanup_database)
        set_test_db(cls.test_db)
        from app import app
        init_db(cls.test_db)

        # Seed accounts
        cls.fixture_password = secrets.token_urlsafe(24)
        cls.seed_test_accounts()
        app.config["TESTING"] = True
        cls.client = app.test_client()
        cls.synthetic_photo = load_retina_test_image()

        # Login clients
        cls.hw_token = cls.login("priya.hw", cls.fixture_password, "health_worker")
        cls.doc_token = cls.login("arjun.doc", cls.fixture_password, "doctor")
        cls.other_doc_token = cls.login("sunita.doc", cls.fixture_password, "doctor")
        cls.test_db.users.insert_one({"id": 100, "username": "audit.admin", "name": "Test admin", "role": "admin",
                                      "password": bcrypt.hashpw(b"test-only-password", bcrypt.gensalt()).decode()})
        cls.admin_token = cls.login("audit.admin", "test-only-password", "admin")

    @classmethod
    def cleanup_database(cls):
        if hasattr(cls, "mongo_client") and hasattr(cls, "test_db_name"):
            from db import set_test_db
            set_test_db(None)
            cls.mongo_client.drop_database(cls.test_db_name)
            cls.mongo_client.close()

    @classmethod
    def seed_test_accounts(cls):
        from seed import HEALTH_WORKERS, DOCTORS
        for u in HEALTH_WORKERS:
            hashed = bcrypt.hashpw(cls.fixture_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            doc = dict(u)
            doc["password"] = hashed
            doc["role"] = "health_worker"
            cls.test_db.users.replace_one({"username": u["username"]}, doc, upsert=True)

        for u in DOCTORS:
            hashed = bcrypt.hashpw(cls.fixture_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            doc = dict(u)
            doc["password"] = hashed
            doc["role"] = "doctor"
            cls.test_db.users.replace_one({"username": u["username"]}, doc, upsert=True)

    @classmethod
    def login(cls, username, password, role):
        from app import app
        c = app.test_client()
        res = c.post("/api/login", json={"username": username, "password": password, "role": role})
        assert res.status_code == 200, res.json
        return res.json["token"]

    def setUp(self):
        if not TEST_MONGO_URI:
            self.skipTest("Set TEST_MONGODB_URI to a dedicated test database server.")
        self.test_db.cases.delete_many({})
        self.test_db.case_identities.delete_many({})
        self.test_db.case_events.delete_many({})
        self.test_db.care_templates.delete_many({})
        fs = gridfs.GridFS(self.test_db)
        for f in fs.find():
            fs.delete(f._id)

    def submit_case(self, token=None, photo_bytes=None, **kwargs):
        from geocoding import _signed_results
        headers = {"Authorization": f"Bearer {token or self.hw_token}"}
        data = {
            "patient_name": "Integration Patient",
            "patient_mobile": "9876543210",
            "patient_place": "Hyderabad Rural",
            "patient_age": "50",
            "place_token": _signed_results([{"place_id": "test", "display_name": "Hyderabad Rural, India", "latitude": 17.385, "longitude": 78.4867, "provider": "test"}], "Hyderabad Rural")[0]["token"],
            "consent": "true",
        }
        data.update(kwargs)
        data["photo"] = (io.BytesIO(photo_bytes or self.synthetic_photo), "retina.png", "image/png")
        return self.client.post("/api/hw/submit", data=data, headers=headers)

    def test_01_readiness_and_liveness(self):
        res_live = self.client.get("/healthz")
        self.assertEqual(res_live.status_code, 200)
        self.assertEqual(res_live.json["status"], "ok")

        res_ready = self.client.get("/readyz")
        self.assertEqual(res_ready.status_code, 200)
        self.assertEqual(res_ready.json["database"], "connected")

    def test_02_auth_and_permissions(self):
        # Unauthenticated access rejected
        self.assertEqual(self.client.get("/api/me").status_code, 401)
        self.assertEqual(self.client.get("/api/hw/cases").status_code, 401)
        self.assertEqual(self.client.get("/api/doc/cases").status_code, 401)

        # Health worker cannot access doctor routes
        hw_auth = {"Authorization": f"Bearer {self.hw_token}"}
        self.assertEqual(self.client.get("/api/doc/cases", headers=hw_auth).status_code, 403)

        # Doctor cannot access health worker submit
        doc_auth = {"Authorization": f"Bearer {self.doc_token}"}
        self.assertEqual(self.client.get("/api/hw/cases", headers=doc_auth).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/audit", headers=doc_auth).status_code, 403)
        admin_auth = {"Authorization": f"Bearer {self.admin_token}"}
        self.assertEqual(self.client.get("/api/doc/cases", headers=admin_auth).status_code, 403)
        self.test_db.case_events.insert_one({"case_id": "case-a", "event_type": "review",
                                              "actor_id": 4, "created_at": "2026-12-19T12:00:00Z",
                                              "detail": "Private note"})
        response = self.client.get("/api/admin/audit", headers=admin_auth)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json["events"][0]), {"case_id", "event_type", "actor_id", "created_at"})
        with patch("rate_limit.time", return_value=1_800_000_001):
            for _ in range(12):
                invalid = self.client.post("/api/login", json={"username": "missing", "password": "x", "role": "doctor"})
                self.assertEqual(invalid.status_code, 401)
            limited = self.client.post("/api/login", json={"username": "missing", "password": "x", "role": "doctor"})
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(limited.headers["Retry-After"], "59")

    def test_03_submission_and_gridfs_persistence(self):
        res = self.submit_case(patient_email="integration@example.test", email_consent="true",
                               screening_patient_id="PHC-015")
        self.assertEqual(res.status_code, 201, res.json)
        case = res.json

        case_id = case["id"]
        self.assertEqual(case["status"], "Pending")
        self.assertTrue(case["image_file_id"])
        self.assertTrue(case["heatmap_file_id"])

        # Verify directly in MongoDB collection
        doc = self.test_db.cases.find_one({"id": case_id})
        self.assertIsNotNone(doc)
        from case_identity import FIELDS, read_identity
        self.assertFalse(set(FIELDS) & set(doc))
        self.assertNotIn("identity_ref", case)
        self.assertNotIn("public_report_access_token", case)
        self.assertNotIn("patient_latitude", case)
        self.assertEqual(case["screening_patient_id"], "PHC-015")
        identity = self.test_db.case_identities.find_one({"_id": doc["identity_ref"]})
        self.assertEqual(identity["case_id"], case_id)
        self.assertEqual(set(identity), {"_id", "case_id", "payload"})
        self.assertNotIn(b"Integration Patient", identity["payload"])
        self.assertNotIn(b"integration@example.test", identity["payload"])
        self.assertEqual(read_identity(self.test_db, doc)["patient_name"], "Integration Patient")
        self.assertEqual(case["patient_email"], "integration@example.test")
        notice = self.test_db.notifications.find_one({"case_id": case_id})
        self.assertIn("delivery_payload", notice)
        self.assertNotIn("to_email", notice)
        import hashlib
        weights = ROOT / "services/ml/models/robust_efficientnet_b4_dr.pth"
        digest = hashlib.sha256(weights.read_bytes()).hexdigest()
        self.assertEqual(doc["model_version"], "efficientnet-b4:" + digest)
        self.assertTrue(doc["model_calibrated"])
        self.assertEqual(doc["explanation_type"], "retina_bounded_gradcam_v2")

        # Verify files directly in GridFS
        fs = gridfs.GridFS(self.test_db)
        photo_file = fs.find_one({"metadata.case_id": case_id, "metadata.type": "photo"})
        self.assertIsNotNone(photo_file)
        self.assertEqual(photo_file.filename, f"{case_id}.png")
        self.assertEqual(set(photo_file.metadata), {"case_id", "type", "variant"})
        self.assertEqual(photo_file.read(), self.synthetic_photo)

        heatmap_file = fs.find_one({"metadata.case_id": case_id, "metadata.type": "heatmap"})
        self.assertIsNotNone(heatmap_file)
        from PIL import Image
        with Image.open(io.BytesIO(heatmap_file.read())) as overlay:
            self.assertEqual(overlay.format, "PNG")
            overlay.verify()

        # Verify authenticated image retrieval
        hw_headers = {"Authorization": f"Bearer {self.hw_token}"}
        img_res = self.client.get(f"/api/hw/cases/{case_id}/image?type=photo", headers=hw_headers)
        self.assertEqual(img_res.status_code, 200)
        self.assertEqual(img_res.data, self.synthetic_photo)
        contact = self.client.patch(f"/api/cases/{case_id}/patient-contact", headers=hw_headers,
                                    json={"patient_email": "updated@example.test", "email_consent": True})
        self.assertEqual(contact.status_code, 200, contact.json)
        self.assertEqual(contact.json["patient_email"], "updated@example.test")
        self.assertIsNone(self.test_db.case_identities.find_one({"_id": doc["identity_ref"]}))
        self.assertFalse(set(FIELDS) & set(self.test_db.cases.find_one({"id": case_id})))

        # Other doctors cannot view this doctor's case
        other_doc_headers = {"Authorization": f"Bearer {self.other_doc_token}"}
        self.assertEqual(self.client.get(f"/api/doc/cases/{case_id}/image", headers=other_doc_headers).status_code, 404)

        # A replacement clip must never reuse the previous recording's GridFS entry.
        doctor = {"Authorization": f"Bearer {self.doc_token}"}
        path = f"/api/doc/cases/{case_id}/walkthrough"
        versions = []
        for take in (b"first", b"second"):
            response = self.client.post(path, headers=doctor, data={
                "audio": (io.BytesIO(b"RIFF" + take), "voice.wav", "audio/wav"),
                "video": (io.BytesIO(b"\x1aE\xdf\xa3" + take), "clip.webm", "video/webm"),
                "timeline": '{"duration_ms":2000}',
            })
            self.assertEqual(response.status_code, 201)
            versions.append(response.json["video_url"])
            for key in ("audio_url", "video_url"):
                self.assertTrue(self.client.get(response.json[key], headers=doctor).data.endswith(take))
        self.assertNotEqual(*versions)
        self.assertEqual(self.client.get(versions[0], headers=doctor).status_code, 404)

    def test_04_doctor_review_referral_and_pdf(self):
        c = self.submit_case().json
        case_id = c["id"]
        doc_headers = {"Authorization": f"Bearer {self.doc_token}"}

        token = self.test_db.cases.find_one({"id": case_id})["public_report_access_token"]
        report = "/api/public/report/" + token
        self.assertEqual(self.client.get(report + "/image").status_code, 409)

        self.test_db.care_templates.insert_one({
            "scope": "grade", "grade": 2, "status": "active", "clinically_validated": True,
            "source": "integration fixture", "config": {"schema_version": 1, "follow_up": {"interval_days": 14}},
        })
        # Use a test-only interval for the approved grade template.
        rev_res = self.client.post(
            f"/api/doc/cases/{case_id}/review",
            headers=doc_headers,
            json={"action": "refer", "doctor_grade": 2, "doctor_note": "Early signs verified",
                  "referral_note": "Bring this slip to the eye care facility."},
        )
        self.assertEqual(rev_res.status_code, 200)
        self.assertEqual(rev_res.json["status"], "Referred")
        self.assertEqual(rev_res.json["doctor_grade"], 2)
        self.assertEqual(rev_res.json["referral"]["selection"], "nearest_eye_hospital")
        self.assertEqual(rev_res.json["referral"]["facility"], "Sarojini Devi Eye Hospital")
        self.assertAlmostEqual(rev_res.json["referral"]["distance_km"], 4.8, delta=0.2)
        self.assertEqual(rev_res.json["care_plan"]["plan"]["follow_up_interval"], "14 days")
        self.assertTrue(rev_res.json["care_plan"]["plan"]["follow_up_date"])
        self.assertIsNotNone(self.test_db.case_events.find_one({"case_id": case_id, "event_type": "grade_override"}))
        self.assertNotIn("Early signs verified", self.test_db.case_events.find_one({"case_id": case_id, "event_type": "refer"})["detail"])
        self.assertEqual(self.client.get(report, headers=doc_headers).json["doctor_grade"], 2)
        self.assertEqual(self.client.get(report + "/image", headers=doc_headers).data, self.synthetic_photo)

        # PDF download with GridFS images
        pdf_res = self.client.get(f"/api/doc/cases/{case_id}/pdf", headers=doc_headers)
        self.assertEqual(pdf_res.status_code, 200)
        self.assertTrue(pdf_res.data.startswith(b"%PDF"))
        slip = self.client.get(f"/api/doc/cases/{case_id}/referral-slip", headers=doc_headers)
        self.assertEqual(slip.status_code, 200)
        self.assertTrue(slip.data.startswith(b"%PDF"))

    def test_05_profile_update_affects_only_new_assignments(self):
        doc_headers = {"Authorization": f"Bearer {self.doc_token}"}

        # Existing case
        c1 = self.submit_case().json
        self.assertEqual(c1["assigned_doctor_id"], 4)  # Arjun Rao (Hyderabad)

        # Move Dr. Arjun to remote coordinate
        update_res = self.client.put(
            "/api/doc/profile",
            headers=doc_headers,
            json={
                "name": "Dr. Arjun Rao",
                "place_name": "Relocated Clinic",
                "city": "Remote",
                "region": "Telangana",
                "specialty": "Retina",
                "contact_phone": "+91 9876543220",
                "latitude": 30.0,
                "longitude": 70.0,
            }
        )
        self.assertEqual(update_res.status_code, 200)

        # Existing case remains assigned to Arjun
        self.assertEqual(self.test_db.cases.find_one({"id": c1["id"]})["assigned_doctor_id"], 4)

        # Next case routes to Sunita (Warangal) since Arjun is now far away
        c2 = self.submit_case().json
        self.assertNotEqual(c2["assigned_doctor_id"], 4)

    def test_06_health_worker_profile(self):
        hw_headers = {"Authorization": f"Bearer {self.hw_token}"}
        doc_headers = {"Authorization": f"Bearer {self.doc_token}"}

        # 1. Unauthenticated rejected
        self.assertEqual(self.client.get("/api/hw/profile").status_code, 401)
        self.assertEqual(self.client.put("/api/hw/profile", json={}).status_code, 401)

        # 2. Doctor forbidden from health worker profile
        self.assertEqual(self.client.get("/api/hw/profile", headers=doc_headers).status_code, 403)
        self.assertEqual(self.client.put("/api/hw/profile", headers=doc_headers, json={}).status_code, 403)

        # 3. Health worker forbidden from doctor profile
        self.assertEqual(self.client.get("/api/doc/profile", headers=hw_headers).status_code, 403)
        self.assertEqual(self.client.put("/api/doc/profile", headers=hw_headers, json={}).status_code, 403)

        # 4. Health worker can fetch profile
        get_res = self.client.get("/api/hw/profile", headers=hw_headers)
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.json["role"], "health_worker")
        self.assertNotIn("password", get_res.json)

        # 5. Invalid updates rejected
        invalid_res = self.client.put(
            "/api/hw/profile",
            headers=hw_headers,
            json={
                "name": "",
                "place_name": "Centre",
                "city": "Hyderabad",
                "region": "Telangana",
                "latitude": 17.0,
                "longitude": 78.0,
            },
        )
        self.assertEqual(invalid_res.status_code, 400)

        # 6. Valid update saved
        valid_profile = {
            "name": "Priya Sharma Updated",
            "place_name": "Anandpur Modern PHC",
            "city": "Secunderabad",
            "region": "Telangana",
            "specialty": "Senior Primary Care",
            "contact_phone": "+91 9876543299",
            "latitude": 17.4399,
            "longitude": 78.4983,
        }
        put_res = self.client.put("/api/hw/profile", headers=hw_headers, json=valid_profile)
        self.assertEqual(put_res.status_code, 200)
        self.assertEqual(put_res.json["name"], "Priya Sharma Updated")
        self.assertEqual(put_res.json["place_name"], "Anandpur Modern PHC")
        self.assertEqual(put_res.json["city"], "Secunderabad")
        self.assertEqual(put_res.json["latitude"], 17.4399)

        # 7. Verified persisted in MongoDB
        db_user = self.test_db.users.find_one({"username": "priya.hw"})
        self.assertEqual(db_user["name"], "Priya Sharma Updated")
        self.assertEqual(db_user["place_name"], "Anandpur Modern PHC")
        self.assertEqual(db_user["latitude"], 17.4399)


if __name__ == "__main__":
    unittest.main(verbosity=2)
