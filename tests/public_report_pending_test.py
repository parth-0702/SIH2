"""Public QR report must withhold clinical details until doctor review."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

os.environ.setdefault("SECRET_KEY", "public-report-pending-test-secret-key32")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("MONGODB_URI", "")


class FakeResult:
    def __init__(self, matched_count=1):
        self.matched_count = matched_count
        self.modified_count = matched_count


class FakeCollection:
    def __init__(self, rows=None):
        self.rows = [dict(r) for r in (rows or [])]

    def find_one(self, query, projection=None, sort=None):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                return row
        return None

    def find(self, query=None, projection=None):
        query = query or {}
        return [row for row in self.rows if all(row.get(k) == v for k, v in query.items())]

    def update_one(self, query, update):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                row.update(update.get("$set", {}))
                return FakeResult(1)
        return FakeResult(0)

    def insert_one(self, doc):
        self.rows.append(dict(doc))
        return MagicMock(inserted_id="x")

    def create_index(self, *_a, **_k):
        return None


class FakeDB:
    def __init__(self, cases, users=None):
        import mongomock
        self.request_limits = mongomock.MongoClient().test.request_limits
        self.cases = FakeCollection(cases)
        self.users = FakeCollection(users or [
            {"id": 1, "role": "doctor", "name": "West", "place_name": "West Hospital"},
            {"id": 10, "role": "health_worker", "name": "Priya", "place_name": "Clinic"},
        ])
        self.case_events = FakeCollection()
        self.notifications = FakeCollection()
        self.care_plans = FakeCollection()
        self.transfer_requests = FakeCollection()


class PublicReportPendingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from db import set_test_db
        from app import app

        cls.app = app
        cls.app.config["TESTING"] = True
        cls._set_test_db = staticmethod(set_test_db)

    def setUp(self):
        self.pending = {
            "id": "case-pending-report",
            "public_report_access_token": "pending-token",
            "health_worker_id": 10,
            "assigned_doctor_id": 1,
            "status": "Pending",
            "patient_name": "Pending Patient",
            "patient_mobile": "9876543210",
            "patient_place": "Village",
            "patient_age": 40,
            "ai_grade": 3,
            "ai_confidence": 0.91,
            "doctor_grade": None,
            "doctor_note": "secret clinical note",
            "referral_note": "",
            "image_file_id": "img1",
            "heatmap_file_id": "hm1",
            "class_probabilities": {"0": 0.01, "3": 0.9},
            "submitted_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
            "urgent": 1,
            "simulated": 0,
        }
        self.reviewed = {
            **self.pending,
            "id": "case-reviewed-report",
            "public_report_access_token": "reviewed-token",
            "status": "Reviewed",
            "doctor_grade": 2,
            "doctor_note": "Follow up in 6 months",
        }
        self.db = FakeDB([self.pending, self.reviewed])
        type(self)._set_test_db(self.db)
        self.client = self.app.test_client()

    def tearDown(self):
        type(self)._set_test_db(None)

    def test_pending_withholds_clinical_details(self):
        res = self.client.get("/api/public/report/pending-token")
        self.assertEqual(res.status_code, 200, res.json)
        body = res.json
        self.assertTrue(body.get("awaiting_doctor_review"))
        self.assertEqual(body.get("status"), "Pending")
        self.assertIn("awaiting doctor review", (body.get("message") or "").lower())
        for key in (
            "ai_grade", "ai_confidence", "grade_label", "doctor_grade",
            "doctor_note", "class_probabilities", "qc_blur", "heatmap_file_id",
        ):
            self.assertNotIn(key, body)
        self.assertFalse(body.get("has_heatmap"))
        self.assertFalse(any(k.startswith("patient_") for k in body))
        img = self.client.get("/api/public/report/pending-token/image?type=heatmap")
        self.assertEqual(img.status_code, 409)

    def test_reviewed_returns_clinical_details(self):
        from auth import make_token
        url = "/api/public/report/reviewed-token"
        for suffix in ("", "/image", "/pdf"):
            self.assertEqual(self.client.get(url + suffix).status_code, 401)
        self.db.users.rows.extend([{"id": 3, "role": "doctor"}, {"id": 4, "role": "patient", "patient_id": "p4"}])
        for uid, role in [(3, "doctor"), (4, "patient")]:
            headers = {"Authorization": "Bearer " + make_token(uid, role)}
            for suffix in ("", "/image", "/pdf"):
                self.assertEqual(self.client.get(url + suffix, headers=headers).status_code, 403)
        self.db.cases.rows[1]["patient_id"] = "p4"
        res = self.client.get(url, headers=headers)
        self.assertEqual(res.status_code, 200, res.json)
        body = res.json
        self.assertFalse(body.get("awaiting_doctor_review"))
        self.assertEqual(body.get("status"), "Reviewed")
        self.assertEqual(body.get("ai_grade"), 3)
        self.assertEqual(body.get("doctor_grade"), 2)
        self.assertIn("Follow up", body.get("doctor_note") or "")


if __name__ == "__main__":
    unittest.main()
