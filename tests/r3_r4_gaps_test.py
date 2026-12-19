"""Regression tests for R3.4 seeded follow-up intervals and R4.2 endpoint rate limits."""
import re
import logging
import tempfile
import datetime
import json
import os
import secrets
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import mongomock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/backend"))
os.environ.update(
    MONGODB_URI="",
    SECRET_KEY=secrets.token_hex(32),
    ENVIRONMENT="development",
    NOTIFICATIONS_ENABLED="false",
    SMTP_HOST="",
    SENDGRID_API_KEY="",
    RAG_ENABLED="false",
)

import app as server  # noqa: E402
from config import PrivateRequestFilter
from routing import nearest_referral_facility
from auth import make_token  # noqa: E402
from db import init_db, set_test_db  # noqa: E402
from follow_up import apply_grade_follow_up  # noqa: E402
from config_resolver import resolve_patient_config  # noqa: E402
from seed_templates import SEED_SOURCE, seed  # noqa: E402


DEMO_ENV = {"ENVIRONMENT": "development", "RENDER": "", "NETRA_DEMO_TEMPLATES": "1",
            "MONGODB_URI": "mongodb://localhost:27017", "MONGODB_DB_NAME": "netrascreen_team_demo"}


class R3R4GapsTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().r3r4_test
        set_test_db(self.db)
        init_db(self.db)
        self.db.users.insert_many([
            {"id": 1, "role": "health_worker", "username": "hw1", "name": "HW One", "place_name": "PHC"},
            {"id": 2, "role": "doctor", "username": "doc1", "name": "Dr One", "place_name": "Hospital", "latitude": 17.4, "longitude": 78.4},
        ])
        self.client = server.app.test_client()

    def test_nearest_eye_hospital_only_uses_valid_sites_and_patient_location(self):
        self.assertIsNone(nearest_referral_facility({}))
        self.assertIsNone(nearest_referral_facility({"patient_latitude": 100, "patient_longitude": 0}))
        case = {"patient_latitude": 16.9571, "patient_longitude": 82.23078}
        self.assertEqual(nearest_referral_facility(case)["facility"], "D V Raju Eye Hospital")
        self.assertIsNone(nearest_referral_facility(case, [{"name": "Invalid", "latitude": -200,
                                                             "longitude": 0},
                                                            {"name": "Closed", "latitude": 16.95,
                                                             "longitude": 82.23, "active": False}]))

    def test_staff_queues_keep_readable_cases_when_an_identity_is_unavailable(self):
        from case_identity import write_identity
        assignment = {"assigned_doctor_id": 2, "health_worker_id": 1, "status": "Pending"}
        self.db.cases.insert_one({"id": "readable", "patient_name": "Synthetic Patient", **assignment})
        with patch.dict(os.environ, {"PATIENT_DATA_KEY": secrets.token_urlsafe(32)}):
            ref = write_identity(self.db, "encrypted", {"patient_name": "Protected Patient"})
        self.db.cases.insert_one({
            "id": "encrypted", "identity_ref": ref, "patient_email": "stale@example.test",
            "patient_name": "Stale Name", **assignment,
        })
        with patch.dict(os.environ, {"PATIENT_DATA_KEY": secrets.token_urlsafe(32)}):
            for role, uid, path in [("doctor", 2, "/api/doc/cases"), ("health_worker", 1, "/api/hw/cases")]:
                headers = {"Authorization": "Bearer " + make_token(uid, role)}
                response = self.client.get(path, headers=headers)
                self.assertEqual(response.status_code, 200)
                payload = response.json
                rows = payload["cases"] if role == "doctor" else payload
                by_id = {row["id"]: row for row in rows}
                self.assertEqual(by_id["readable"]["patient_name"], "Synthetic Patient")
                locked = by_id["encrypted"]
                self.assertTrue(locked["identity_unavailable"])
                self.assertNotIn("identity_ref", locked)
                self.assertNotIn("patient_email", locked)
                self.assertNotEqual(locked["patient_name"], "Stale Name")
                detail = self.client.get(path + "/encrypted", headers=headers)
                self.assertEqual(detail.status_code, 503)

    def test_only_automatic_seed_approvals_are_withdrawn(self):
        seed(self.db)
        for grade, reviewer in [(0, 0), (1, 77)]:
            self.db.care_templates.update_one({"grade": grade}, {"$set": {
                "config": {"schema_version": 1}, "status": "active", "source": SEED_SOURCE,
                "validated_by": reviewer, "clinically_validated": True}})
        self.assertEqual(seed(self.db), (0, 1))
        self.assertEqual(seed(self.db), (0, 0))
        self.assertFalse(self.db.care_templates.find_one({"grade": 0})["clinically_validated"])
        self.assertEqual(self.db.care_templates.find_one({"grade": 1})["validated_by"], 77)
        self.assertEqual(self.db.config_audit.count_documents({"action": "withdraw_automatic_validation"}), 1)

    @patch.dict(os.environ, DEMO_ENV)
    def test_demo_intervals_never_reach_production_or_shared_databases(self):
        seed(self.db)
        for change in ({"ENVIRONMENT": "production"}, {"RENDER": "true"}, {"NETRA_DEMO_TEMPLATES": ""},
                       {"MONGODB_URI": "mongodb+srv://example.invalid"}, {"MONGODB_DB_NAME": "other"}):
            with patch.dict(os.environ, change):
                self.assertEqual(apply_grade_follow_up(self.db, 2, {}, datetime.datetime.now()), {})

    def test_all_api_routes_reject_malformed_requests(self):
        # Exercise Flask routing and the actual shared hook, including blueprints.
        checked = set()
        for rule in server.app.url_map.iter_rules():
            if not rule.rule.startswith("/api/"):
                continue
            url = re.sub(r"<[^>]+>", "1", rule.rule)
            for method in rule.methods & {"GET", "POST", "PATCH", "PUT", "DELETE"}:
                with self.subTest(endpoint=rule.endpoint, method=method):
                    res = self.client.open(url, method=method, data='{"invalid":',
                                           content_type="application/json")
                    self.assertEqual(res.status_code, 400)
                    self.assertTrue(res.is_json)
                    checked.add((rule.rule, method))
        self.assertGreater(len(checked), 60)

    def test_duplicate_json_properties_and_unknown_login_fields(self):
        for body in ('{"role":"doctor","role":"admin"}', '{"role":"doctor","x":true}'):
            result = self.client.post("/api/login", data=body, content_type="application/json")
            self.assertEqual(result.status_code, 400)

    def test_bad_requests_are_rejected_before_writes(self):
        for payload in ('[1]', '{"x": NaN}', '{"nested":{"$set":1}}', '{"x": 9223372036854775808}',
                        '{"x":', '{"nested":{"a.b":1}}', '{"x":"' + 'a' * 65537 + '"}'):
            with self.subTest(payload=payload[:20]):
                response = self.client.post("/api/login", data=payload, content_type="application/json")
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.is_json)
        self.assertEqual(self.client.get("/api/me", json={}).status_code, 400)
        self.assertEqual(self.client.get("/api/me?p=1&p=2").status_code, 400)
        self.assertEqual(self.client.post("/api/login", data="unexpected", content_type="text/plain").status_code, 415)
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_local_seed_generates_stable_passwords_only_in_ignored_file(self):
        from seed import demo_credentials
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True), \
                patch("config.PROJECT_DIR", Path(folder)), patch("config.IS_PRODUCTION", False), \
                patch("config.MONGODB_URI", "mongodb://localhost:27017/demo"):
            initial = demo_credentials()
            self.assertEqual(len(set(initial.values())), 3)
            self.assertTrue(all(len(value) >= 12 for value in initial.values()))
            self.assertEqual(initial, demo_credentials())
            env_file = Path(folder) / ".netra/.env"
            env_file.write_text("DEMO_WORKER_PASSWORD=" + initial["DEMO_WORKER_PASSWORD"])
            repaired = demo_credentials()
            self.assertEqual(repaired["DEMO_WORKER_PASSWORD"], initial["DEMO_WORKER_PASSWORD"])
            self.assertEqual(repaired, demo_credentials())
            with patch("config.MONGODB_URI", "mongodb://example.invalid:27017/demo"):
                with self.assertRaises(ValueError):
                    demo_credentials()

    def test_access_log_redacts_qr_and_geocoding(self):
        for path in ("/api/public/report/private123/pdf", "/api/notifications/unsubscribe/private123",
                     "/api/hw/geocode?q=private123"):
            record = logging.LogRecord("werkzeug", 20, "", 0, "GET %s HTTP/1.1", (path,), None)
            PrivateRequestFilter().filter(record)
            self.assertNotIn("private123", record.getMessage())

    @patch.dict(os.environ, DEMO_ENV)
    def test_seeded_grade_templates_drive_automatic_follow_up(self):
        seed(self.db)
        now = datetime.datetime(2026, 12, 19, 12, 0, tzinfo=datetime.timezone.utc)
        expected = {0: 365, 1: 180, 2: 90, 3: 30, 4: 7}
        for grade, days in expected.items():
            plan = apply_grade_follow_up(self.db, grade, {}, now)
            self.assertEqual(plan["follow_up_interval"], f"{days} days")
            self.assertEqual(plan["follow_up_date"], (now.date() + datetime.timedelta(days=days)).isoformat())

    @patch.dict(os.environ, DEMO_ENV)
    def test_reviewed_grade_reminders_reach_patient_configuration(self):
        seed(self.db)
        self.db.cases.insert_one({"id": "c1", "patient_id": "p1", "status": "Reviewed",
                                  "doctor_grade": 2, "ai_grade": 4})
        self.assertFalse(resolve_patient_config("p1", db=self.db)["config"]["features"]["reminders"])
        plan = apply_grade_follow_up(self.db, 2, {}, datetime.datetime(2026, 12, 19))
        self.db.care_plans.insert_one({"case_id": "c1", "plan": plan, "version": 1,
                                       "review_snapshot": {"doctor_grade": 2}})
        config = resolve_patient_config("p1", db=self.db)["config"]
        self.assertTrue(config["features"]["reminders"])
        self.assertEqual(config["follow_up"]["reminder_lead_days"], [7, 1])
        self.assertEqual(config["doctor_plan"]["follow_up_date"], plan["follow_up_date"])
        self.db.care_templates.update_one({"scope": "global"}, {"$set": {"config.features.reminders": False, "status": "active", "clinically_validated": True, "source": "reviewed fixture"}})
        self.assertFalse(resolve_patient_config("p1", db=self.db)["config"]["features"]["reminders"])

    @patch("rate_limit.time", return_value=1_800_000_001)
    def test_main_endpoints_enforce_rate_limit_429_with_retry_after(self, _clock):
        hw_headers = {"Authorization": f"Bearer {make_token(1, 'health_worker')}"}
        doc_headers = {"Authorization": f"Bearer {make_token(2, 'doctor')}"}

        # Exhaust hw_geocode (limit 30/60s)
        with patch.object(server, "search_place", return_value=[]):
            for _ in range(30):
                res = self.client.get("/api/hw/geocode?q=Anand", headers=hw_headers)
                self.assertEqual(res.status_code, 200)
            blocked = self.client.get("/api/hw/geocode?q=Anand", headers=hw_headers)
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("Retry-After", blocked.headers)

        # Exhaust doc_ai_draft (limit 20/60s)
        for _ in range(20):
            res = self.client.post("/api/doc/cases/missing-case/generate-ai-draft", headers=doc_headers, json={})
            self.assertEqual(res.status_code, 404)
        blocked_doc = self.client.post("/api/doc/cases/missing-case/generate-ai-draft", headers=doc_headers, json={})
        self.assertEqual(blocked_doc.status_code, 429)
        self.assertIn("Retry-After", blocked_doc.headers)

        for path, headers, limit in [
            ("/api/hw/enhance", hw_headers, 15),
            ("/api/hw/submit", hw_headers, 20),
            ("/api/doc/cases/missing/review", doc_headers, 30),
        ]:
            for _ in range(limit):
                self.assertIn(self.client.post(path, headers=headers).status_code, (400, 404, 415))
            blocked = self.client.post(path, headers=headers)
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(blocked.headers["Retry-After"], "59")


if __name__ == "__main__":
    unittest.main()
