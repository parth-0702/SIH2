"""Forward-case options and reassignment contracts (unit + Flask with fake Mongo)."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

os.environ.setdefault("SECRET_KEY", "forward-case-test-secret-key-32-bytes")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("ALLOW_DEMO_MUTATIONS", "true")
# Avoid real Mongo during import when URI is unset.
os.environ.setdefault("MONGODB_URI", "")

from config import OVERFLOW_THRESHOLD
from routing import build_forward_options, haversine_km, pending_case_count, pending_case_query


class ForwardOptionsUnitTest(unittest.TestCase):
    def setUp(self):
        self.doctors = [
            {"id": 1, "name": "West", "place_name": "West Hospital", "latitude": 0.0, "longitude": 0.0},
            {"id": 2, "name": "East", "place_name": "East Hospital", "latitude": 0.0, "longitude": 10.0},
            {"id": 3, "name": "Mid", "place_name": "Mid Clinic", "latitude": 0.0, "longitude": 4.0},
        ]
        self.pending = {1: 2, 2: 11, 3: 0}

    def test_sorted_by_distance_exactly_one_recommended(self):
        payload = build_forward_options(self.doctors, self.pending, 0.0, 0.1, current_doctor_id=99)
        ids = [row["doctor_id"] for row in payload["doctors"]]
        self.assertEqual(ids, [1, 3, 2])
        recommended = [row for row in payload["doctors"] if row["is_recommended"]]
        self.assertEqual(len(recommended), 1)
        self.assertEqual(recommended[0]["doctor_id"], 1)
        self.assertFalse(payload["location_missing"])
        self.assertEqual(payload["doctors"][0]["distance_km"], round(haversine_km(0.0, 0.1, 0.0, 0.0), 1))
        self.assertTrue(payload["doctors"][2]["is_at_capacity"])
        self.assertEqual(payload["doctors"][2]["pending_cases"], 11)

    def test_current_doctor_excluded_from_recommendation(self):
        payload = build_forward_options(self.doctors, self.pending, 0.0, 0.1, current_doctor_id=1)
        recommended = [row for row in payload["doctors"] if row["is_recommended"]]
        self.assertEqual(len(recommended), 1)
        self.assertEqual(recommended[0]["doctor_id"], 3)
        current = next(row for row in payload["doctors"] if row["doctor_id"] == 1)
        self.assertTrue(current["is_current"])
        self.assertFalse(current["is_recommended"])

    def test_missing_location_sorts_by_name_without_recommendation(self):
        payload = build_forward_options(self.doctors, self.pending, None, None, current_doctor_id=1)
        self.assertTrue(payload["location_missing"])
        names = [row["name"] for row in payload["doctors"]]
        self.assertEqual(names, ["East", "Mid", "West"])
        self.assertTrue(all(row["distance_km"] is None for row in payload["doctors"]))
        self.assertTrue(all(not row["is_recommended"] for row in payload["doctors"]))

    def test_pending_query_matches_doctor_dashboard(self):
        self.assertEqual(
            pending_case_query(7),
            {"assigned_doctor_id": 7, "status": "Pending"},
        )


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
        return FakeCursor([
            dict(row) for row in self.rows
            if all(row.get(k) == v for k, v in query.items())
        ])

    def find_one(self, query, projection=None):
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
        return [dict(row) for row in self.rows if all(row.get(k) == v for k, v in query.items())]


class FakeDB:
    def __init__(self, users, cases):
        from mongomock import MongoClient
        self.request_limits = MongoClient().test.request_limits
        self.users = FakeUsers(users)
        self.cases = FakeCases(cases)
        self.case_events = FakeEvents()


class ForwardCaseFlaskTest(unittest.TestCase):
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
            {"id": 10, "role": "health_worker", "name": "Priya", "username": "priya.hw",
             "place_name": "Clinic", "latitude": 17.0, "longitude": 78.0},
            {"id": 11, "role": "health_worker", "name": "Ravi", "username": "ravi.hw",
             "place_name": "Clinic 2", "latitude": 17.1, "longitude": 78.1},
            {"id": 1, "role": "doctor", "name": "West", "place_name": "West Hospital",
             "latitude": 0.0, "longitude": 0.0},
            {"id": 2, "role": "doctor", "name": "East", "place_name": "East Hospital",
             "latitude": 0.0, "longitude": 10.0},
            {"id": 3, "role": "doctor", "name": "Mid", "place_name": "Mid Clinic",
             "latitude": 0.0, "longitude": 4.0},
        ]
        self.case = {
            "id": "case-forward-1",
            "health_worker_id": 10,
            "assigned_doctor_id": 1,
            "status": "Pending",
            "patient_name": "Patient A",
            "patient_mobile": "9876543210",
            "patient_place": "Village",
            "patient_latitude": 0.0,
            "patient_longitude": 0.1,
            "patient_age": 45,
            "ai_grade": 2,
            "ai_confidence": 0.9,
            "urgent": 0,
            "simulated": 0,
            "submitted_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
        }
        # Extra pending rows so East is at capacity.
        pending_rows = [
            {"id": f"p-{i}", "assigned_doctor_id": 2, "status": "Pending", "health_worker_id": 10, "simulated": 0}
            for i in range(OVERFLOW_THRESHOLD)
        ]
        self.db = FakeDB(self.users, [self.case, *pending_rows])
        type(self)._set_test_db(self.db)
        self.client = self.app.test_client()
        self.hw = {"Authorization": f"Bearer {self.make_token(10, 'health_worker')}"}
        self.other_hw = {"Authorization": f"Bearer {self.make_token(11, 'health_worker')}"}
        self.doc = {"Authorization": f"Bearer {self.make_token(1, 'doctor')}"}

    def tearDown(self):
        type(self)._set_test_db(None)

    def test_forward_options_sorted_and_ownership(self):
        res = self.client.get("/api/cases/case-forward-1/forward-options", headers=self.hw)
        self.assertEqual(res.status_code, 200, res.json)
        body = res.json
        self.assertFalse(body["location_missing"])
        self.assertEqual([d["doctor_id"] for d in body["doctors"]], [1, 3, 2])
        recommended = [d for d in body["doctors"] if d["is_recommended"]]
        self.assertEqual(len(recommended), 1)
        self.assertEqual(recommended[0]["doctor_id"], 3)
        current = next(d for d in body["doctors"] if d["is_current"])
        self.assertEqual(current["doctor_id"], 1)
        self.assertFalse(current["is_recommended"])
        east = next(d for d in body["doctors"] if d["doctor_id"] == 2)
        self.assertTrue(east["is_at_capacity"])
        self.assertEqual(east["pending_cases"], OVERFLOW_THRESHOLD)

        forbidden = self.client.get("/api/cases/case-forward-1/forward-options", headers=self.other_hw)
        self.assertEqual(forbidden.status_code, 403)

        doctor_denied = self.client.get("/api/cases/case-forward-1/forward-options", headers=self.doc)
        self.assertEqual(doctor_denied.status_code, 403)

    def test_forward_options_missing_location(self):
        stored = self.db.cases.find_one({"id": "case-forward-1"})
        stored["patient_latitude"] = None
        stored["patient_longitude"] = None
        res = self.client.get("/api/cases/case-forward-1/forward-options", headers=self.hw)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json["location_missing"])
        self.assertTrue(all(d["distance_km"] is None for d in res.json["doctors"]))
        self.assertTrue(all(not d["is_recommended"] for d in res.json["doctors"]))

    def test_forward_success_event_queues_and_capacity_warning(self):
        before_old = pending_case_count(self.db, 1)
        before_new = pending_case_count(self.db, 2)
        self.assertEqual(before_old, 1)
        self.assertEqual(before_new, OVERFLOW_THRESHOLD)

        res = self.client.post(
            "/api/cases/case-forward-1/forward",
            headers=self.hw,
            json={"doctor_id": 2, "reason": "Nearest doctor unavailable today"},
        )
        self.assertEqual(res.status_code, 200, res.json)
        body = res.json
        self.assertEqual(body["assigned_doctor_id"], 2)
        self.assertEqual(body["forwarded_from_doctor_id"], 1)
        self.assertEqual(body["forwarded_by"], 10)
        self.assertEqual(body["forward_reason"], "Nearest doctor unavailable today")
        self.assertEqual(body["forward_count"], 1)
        self.assertIn("warning", body)
        self.assertIn("capacity", body["warning"].lower())

        self.assertEqual(pending_case_count(self.db, 1), before_old - 1)
        self.assertEqual(pending_case_count(self.db, 2), before_new + 1)

        events = self.db.case_events.find({"case_id": "case-forward-1", "event_type": "forwarded"})
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertEqual(event["from_doctor_id"], 1)
        self.assertEqual(event["to_doctor_id"], 2)
        self.assertEqual(event["forwarded_by"], 10)
        self.assertEqual(event["reason"], "Nearest doctor unavailable today")
        self.assertEqual(event["forward_count"], 1)
        self.assertIn("created_at", event)

        # Previous doctor no longer sees it; new doctor does.
        old_queue = self.client.get("/api/doc/cases", headers=self.doc)
        self.assertEqual(old_queue.status_code, 200)
        self.assertFalse(any(c["id"] == "case-forward-1" for c in old_queue.json["cases"]))

        new_headers = {"Authorization": f"Bearer {self.make_token(2, 'doctor')}"}
        new_queue = self.client.get("/api/doc/cases", headers=new_headers)
        self.assertEqual(new_queue.status_code, 200)
        self.assertTrue(any(c["id"] == "case-forward-1" for c in new_queue.json["cases"]))

        # Forward again to Mid → counter increments and leaves East's queue.
        again = self.client.post(
            "/api/cases/case-forward-1/forward",
            headers=self.hw,
            json={"doctor_id": 3, "reason": "Second hop"},
        )
        self.assertEqual(again.status_code, 200, again.json)
        self.assertEqual(again.json["forward_count"], 2)
        self.assertEqual(again.json["assigned_doctor_id"], 3)
        self.assertEqual(len(self.db.case_events.find({"event_type": "forwarded"})), 2)
        east_after = self.client.get("/api/doc/cases", headers=new_headers)
        self.assertFalse(any(c["id"] == "case-forward-1" for c in east_after.json["cases"]))

    def test_forward_rejects_same_doctor_reviewed_and_unknown(self):
        same = self.client.post(
            "/api/cases/case-forward-1/forward",
            headers=self.hw,
            json={"doctor_id": 1},
        )
        self.assertEqual(same.status_code, 400)

        unknown = self.client.post(
            "/api/cases/case-forward-1/forward",
            headers=self.hw,
            json={"doctor_id": 999},
        )
        self.assertEqual(unknown.status_code, 404)

        stored = self.db.cases.find_one({"id": "case-forward-1"})
        stored["status"] = "Reviewed"
        reviewed = self.client.post(
            "/api/cases/case-forward-1/forward",
            headers=self.hw,
            json={"doctor_id": 3},
        )
        self.assertEqual(reviewed.status_code, 409)

        # Restore pending and ensure wrong HW is rejected.
        stored["status"] = "Pending"
        forbidden = self.client.post(
            "/api/cases/case-forward-1/forward",
            headers=self.other_hw,
            json={"doctor_id": 3},
        )
        self.assertEqual(forbidden.status_code, 403)


if __name__ == "__main__":
    unittest.main()
