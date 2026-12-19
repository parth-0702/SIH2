"""Regression tests for R3.4 seeded follow-up intervals and R4.2 endpoint rate limits."""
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
from auth import make_token  # noqa: E402
from db import init_db, set_test_db  # noqa: E402
from follow_up import apply_grade_follow_up  # noqa: E402
from seed_templates import ensure_usable_defaults, seed  # noqa: E402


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

    def test_seeded_grade_templates_drive_automatic_follow_up(self):
        seed(self.db)
        ensure_usable_defaults(self.db)
        now = datetime.datetime(2026, 12, 19, 12, 0, tzinfo=datetime.timezone.utc)
        expected = {0: 365, 1: 180, 2: 90, 3: 30, 4: 7}
        for grade, days in expected.items():
            plan = apply_grade_follow_up(self.db, grade, {}, now)
            self.assertEqual(plan["follow_up_interval"], f"{days} days")
            self.assertEqual(plan["follow_up_date"], (now.date() + datetime.timedelta(days=days)).isoformat())

    def test_main_endpoints_enforce_rate_limit_429_with_retry_after(self):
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


if __name__ == "__main__":
    unittest.main()
