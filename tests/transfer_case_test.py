"""Doctor-to-doctor transfer request / accept / decline / expiry contracts."""
import datetime
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

os.environ.setdefault("SECRET_KEY", "transfer-case-test-secret-key-32-bytes")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("ALLOW_DEMO_MUTATIONS", "true")
os.environ.setdefault("MONGODB_URI", "")
os.environ["TRANSFER_TIMEOUT_URGENT_MIN"] = "30"
os.environ["TRANSFER_TIMEOUT_NORMAL_HOURS"] = "24"

from transfers import compute_expires_at, expire_overdue_transfers, is_transfer_urgent, to_iso


class FakeResult:
    def __init__(self, matched_count):
        self.matched_count = matched_count
        self.modified_count = matched_count


class FakeUsers:
    def __init__(self, rows):
        self.rows = rows

    def find(self, query, projection=None):
        return [dict(row) for row in self.rows if all(row.get(k) == v for k, v in query.items())]

    def find_one(self, query, projection=None):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                return dict(row)
        return None


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows

    def sort(self, *_args, **_kwargs):
        return self

    def __iter__(self):
        return iter(self.rows)


class FakeCases:
    def __init__(self, rows):
        self.rows = [dict(row) for row in rows]

    def find(self, query=None, projection=None):
        query = query or {}
        return FakeCursor([dict(row) for row in self.rows if all(row.get(k) == v for k, v in query.items())])

    def find_one(self, query, projection=None, sort=None):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                return row
        return None

    def count_documents(self, query):
        return sum(1 for row in self.rows if all(row.get(k) == v for k, v in query.items()))

    def update_one(self, query, update):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                row.update(update.get("$set", {}))
                return FakeResult(1)
        return FakeResult(0)


class FakeEvents:
    def __init__(self):
        self.rows = []

    def insert_one(self, doc):
        self.rows.append(dict(doc))
        return MagicMock(inserted_id="evt1")

    def find(self, query=None):
        query = query or {}
        return FakeCursor([dict(row) for row in self.rows if all(row.get(k) == v for k, v in query.items())])


class FakeTransfers:
    def __init__(self, rows=None):
        self.rows = [dict(row) for row in (rows or [])]

    def find(self, query=None, projection=None):
        query = query or {}
        return [row for row in self.rows if all(row.get(k) == v for k, v in query.items())]

    def find_one(self, query, projection=None):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                return row
        return None

    def insert_one(self, doc):
        self.rows.append(dict(doc))
        return MagicMock(inserted_id="tr1")

    def update_one(self, query, update):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                row.update(update.get("$set", {}))
                return FakeResult(1)
        return FakeResult(0)

    def create_index(self, *_args, **_kwargs):
        return None


class FakeCarePlans:
    def find_one(self, *_args, **_kwargs):
        return None


class FakeDB:
    def __init__(self, users, cases, transfers=None):
        from mongomock import MongoClient
        self.request_limits = MongoClient().test.request_limits
        self.users = FakeUsers(users)
        self.cases = FakeCases(cases)
        self.case_events = FakeEvents()
        self.transfer_requests = FakeTransfers(transfers)
        self.care_plans = FakeCarePlans()


class TransferHelpersTest(unittest.TestCase):
    def test_urgent_timeout_and_grade_gate(self):
        now = datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)
        urgent_exp = compute_expires_at(True, now)
        normal_exp = compute_expires_at(False, now)
        self.assertEqual((urgent_exp - now).total_seconds(), 30 * 60)
        self.assertEqual((normal_exp - now).total_seconds(), 24 * 3600)
        self.assertTrue(is_transfer_urgent({"ai_grade": 3, "urgent": 0}))
        self.assertFalse(is_transfer_urgent({"ai_grade": 1, "urgent": 0}))


class TransferCaseFlaskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from db import set_test_db
        from app import app
        from auth import make_token

        cls.app = app
        cls.app.config["TESTING"] = True
        cls._set_test_db = staticmethod(set_test_db)
        cls.make_token = staticmethod(make_token)

    def setUp(self):
        self.users = [
            {"id": 1, "role": "doctor", "name": "West", "place_name": "West Hospital",
             "latitude": 0.0, "longitude": 0.0},
            {"id": 2, "role": "doctor", "name": "East", "place_name": "East Hospital",
             "latitude": 0.0, "longitude": 10.0},
            {"id": 3, "role": "doctor", "name": "Mid", "place_name": "Mid Clinic",
             "latitude": 0.0, "longitude": 4.0},
            {"id": 10, "role": "health_worker", "name": "Priya", "place_name": "Clinic",
             "latitude": 17.0, "longitude": 78.0},
        ]
        self.case = {
            "id": "case-transfer-1",
            "health_worker_id": 10,
            "assigned_doctor_id": 1,
            "status": "Pending",
            "patient_name": "Patient T",
            "patient_mobile": "9876543210",
            "patient_place": "Village",
            "patient_latitude": 0.0,
            "patient_longitude": 0.1,
            "patient_age": 50,
            "ai_grade": 2,
            "ai_confidence": 0.88,
            "urgent": 0,
            "simulated": 0,
            "forward_count": 0,
            "submitted_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
        }
        self.db = FakeDB(self.users, [self.case])
        # Point at the live FakeCases row so mutations affect the DB under test.
        self.case = self.db.cases.rows[0]
        type(self)._set_test_db(self.db)
        self.client = self.app.test_client()
        self.doc1 = {"Authorization": f"Bearer {self.make_token(1, 'doctor')}"}
        self.doc2 = {"Authorization": f"Bearer {self.make_token(2, 'doctor')}"}
        self.hw = {"Authorization": f"Bearer {self.make_token(10, 'health_worker')}"}

    def tearDown(self):
        type(self)._set_test_db(None)

    def _create(self, headers=None, doctor_id=2, reason_type="second_opinion", **extra):
        body = {"doctor_id": doctor_id, "reason_type": reason_type, "note": "Please advise"}
        body.update(extra)
        return self.client.post(
            "/api/cases/case-transfer-1/transfer-request",
            headers=headers or self.doc1,
            json=body,
        )

    def test_request_rules(self):
        not_owner = self._create(headers=self.doc2)
        self.assertEqual(not_owner.status_code, 403)

        same = self._create(doctor_id=1)
        self.assertEqual(same.status_code, 400)

        ok = self._create()
        self.assertEqual(ok.status_code, 201, ok.json)
        self.assertEqual(ok.json["status"], "pending")
        self.assertEqual(ok.json["from_doctor_id"], 1)
        self.assertEqual(ok.json["to_doctor_id"], 2)
        self.assertFalse(ok.json["is_urgent"])
        self.assertEqual(self.case["assigned_doctor_id"], 1)  # not moved yet

        dup = self._create()
        self.assertEqual(dup.status_code, 409)

        self.case["status"] = "Reviewed"
        self.db.transfer_requests.rows.clear()
        reviewed = self._create()
        self.assertEqual(reviewed.status_code, 409)

        events = [e for e in self.db.case_events.rows if e["event_type"] == "transfer_requested"]
        self.assertTrue(events)

    def test_transfer_options_exclude_sender_and_recommend_nearest(self):
        res = self.client.get("/api/cases/case-transfer-1/transfer-options", headers=self.doc1)
        self.assertEqual(res.status_code, 200, res.json)
        ids = [d["doctor_id"] for d in res.json["doctors"]]
        self.assertNotIn(1, ids)
        self.assertEqual(ids[0], 3)  # Mid closer than East from lon 0.1
        recommended = [d for d in res.json["doctors"] if d["is_recommended"]]
        self.assertEqual(len(recommended), 1)
        self.assertEqual(recommended[0]["doctor_id"], 3)

    def test_incoming_summary_only(self):
        created = self._create().json
        inbox = self.client.get("/api/doctor/transfer-requests", headers=self.doc2)
        self.assertEqual(inbox.status_code, 200)
        incoming = inbox.json["incoming"]
        self.assertEqual(len(incoming), 1)
        item = incoming[0]
        self.assertEqual(item["id"], created["id"])
        self.assertEqual(item["patient_name"], "Patient T")
        self.assertEqual(item["from_doctor_name"], "West")
        self.assertNotIn("image_file_id", item)
        self.assertNotIn("heatmap_file_id", item)
        self.assertNotIn("class_probabilities", item)

    def test_accept_moves_case_atomically_and_updates_queues(self):
        created = self._create().json
        before_old = self.db.cases.count_documents({"assigned_doctor_id": 1, "status": "Pending"})
        before_new = self.db.cases.count_documents({"assigned_doctor_id": 2, "status": "Pending"})

        accepted = self.client.post(
            f"/api/transfer-requests/{created['id']}/accept",
            headers=self.doc2,
            json={},
        )
        self.assertEqual(accepted.status_code, 200, accepted.json)
        self.assertEqual(accepted.json["assigned_doctor_id"], 2)
        self.assertEqual(accepted.json["forward_count"], 1)
        self.assertEqual(accepted.json["transferred_from_doctor_id"], 1)
        self.assertEqual(accepted.json["transferred_from_doctor_name"], "West")

        self.assertEqual(
            self.db.cases.count_documents({"assigned_doctor_id": 1, "status": "Pending"}),
            before_old - 1,
        )
        self.assertEqual(
            self.db.cases.count_documents({"assigned_doctor_id": 2, "status": "Pending"}),
            before_new + 1,
        )
        req = self.db.transfer_requests.find_one({"id": created["id"]})
        self.assertEqual(req["status"], "accepted")
        self.assertTrue(any(e["event_type"] == "transfer_accepted" for e in self.db.case_events.rows))

        old_queue = self.client.get("/api/doc/cases", headers=self.doc1)
        new_queue = self.client.get("/api/doc/cases", headers=self.doc2)
        self.assertFalse(any(c["id"] == "case-transfer-1" for c in old_queue.json["cases"]))
        self.assertTrue(any(c["id"] == "case-transfer-1" for c in new_queue.json["cases"]))

    def test_decline_and_cancel_keep_sender(self):
        created = self._create().json
        declined = self.client.post(
            f"/api/transfer-requests/{created['id']}/decline",
            headers=self.doc2,
            json={"decline_reason": "Not my specialty"},
        )
        self.assertEqual(declined.status_code, 200, declined.json)
        self.assertEqual(declined.json["status"], "declined")
        self.assertEqual(self.case["assigned_doctor_id"], 1)
        self.assertTrue(any(e["event_type"] == "transfer_declined" for e in self.db.case_events.rows))

        created2 = self._create(doctor_id=3).json
        cancelled = self.client.post(
            f"/api/transfer-requests/{created2['id']}/cancel",
            headers=self.doc1,
            json={},
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.json)
        self.assertEqual(cancelled.json["status"], "cancelled")
        self.assertEqual(self.case["assigned_doctor_id"], 1)
        self.assertTrue(any(e["event_type"] == "transfer_cancelled" for e in self.db.case_events.rows))

    def test_accept_race_when_case_changed(self):
        created = self._create().json
        self.case["status"] = "Reviewed"
        raced = self.client.post(
            f"/api/transfer-requests/{created['id']}/accept",
            headers=self.doc2,
            json={},
        )
        self.assertEqual(raced.status_code, 409)
        self.assertEqual(self.db.transfer_requests.find_one({"id": created["id"]})["status"], "pending")

    def test_expiry_urgent_and_normal(self):
        created = self._create().json
        past = to_iso(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1))
        self.db.transfer_requests.find_one({"id": created["id"]})["expires_at"] = past
        expired_count = expire_overdue_transfers(self.db)
        self.assertEqual(expired_count, 1)
        self.assertEqual(self.db.transfer_requests.find_one({"id": created["id"]})["status"], "expired")
        self.assertEqual(self.case["assigned_doctor_id"], 1)
        self.assertTrue(any(e["event_type"] == "transfer_expired" for e in self.db.case_events.rows))

        # Urgent case timeout helper
        urgent_case = {"ai_grade": 4, "urgent": 1}
        self.assertTrue(is_transfer_urgent(urgent_case))
        now = datetime.datetime.now(datetime.timezone.utc)
        self.assertLess(
            (compute_expires_at(True, now) - now).total_seconds(),
            (compute_expires_at(False, now) - now).total_seconds(),
        )

        # Listing triggers expiry
        self.case["status"] = "Pending"
        self.case["ai_grade"] = 4
        self.db.transfer_requests.rows.clear()
        created2 = self._create(reason_type="specialist_needed").json
        self.assertTrue(created2["is_urgent"])
        self.db.transfer_requests.find_one({"id": created2["id"]})["expires_at"] = past
        inbox = self.client.get("/api/doctor/transfer-requests", headers=self.doc2)
        self.assertEqual(inbox.status_code, 200)
        self.assertEqual(
            self.db.transfer_requests.find_one({"id": created2["id"]})["status"],
            "expired",
        )


if __name__ == "__main__":
    unittest.main()
