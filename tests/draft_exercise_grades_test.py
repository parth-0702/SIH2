"""Regression: generate-ai-draft returns 200 with exercise_suggestions for every grade mode."""
from __future__ import annotations

import copy
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))
os.environ["ENVIRONMENT"] = "development"
os.environ["MONGODB_URI"] = ""
os.environ["RAG_ENABLED"] = "false"
os.environ.setdefault("SECRET_KEY", "draft-exercise-grades-test-secret")

import mongomock
from app import app
from auth import make_token
from db import init_db, set_test_db
from personalized_draft_fixture import provider_fixture


class DraftExerciseGradesTest(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-grade-test-key", "NOTIFICATIONS_ENABLED": "false"})
        self.env.start()
        self.provider = patch("care_rag._provider_generate", side_effect=provider_fixture)
        self.provider.start()
        self.addCleanup(self.provider.stop)
        self.db = mongomock.MongoClient().draft_exercise_grades_test
        set_test_db(self.db)
        init_db(self.db)
        self.db.users.insert_one({
            "id": 1, "username": "doctor", "name": "Doctor", "role": "doctor",
            "place_name": "Test clinic",
        })
        self.client = app.test_client()
        self.headers = {
            "Authorization": f"Bearer {make_token(1, 'doctor')}",
            "Content-Type": "application/json",
        }

    def tearDown(self):
        set_test_db(None)
        self.env.stop()

    def _insert_case(self, *, case_id: str, ai_grade, doctor_grade=None):
        case = {
            "id": case_id,
            "patient_id": f"p-{case_id}",
            "patient_name": f"Draft Grade {ai_grade}",
            "patient_age": 50,
            "assigned_doctor_id": 1,
            "health_worker_id": 3,
            "ai_grade": ai_grade,
            "doctor_grade": doctor_grade,
            "status": "Pending",
            "submitted_at": "2026-10-01T00:00:00+00:00",
            "updated_at": "2026-10-01T00:00:00+00:00",
        }
        self.db.cases.insert_one(copy.deepcopy(case))
        self.db.patients.insert_one({"id": case["patient_id"]})
        return case_id

    def _draft(self, case_id, body):
        return self.client.post(
            f"/api/doc/cases/{case_id}/generate-ai-draft",
            headers=self.headers,
            json=body,
        )

    def _assert_ok_with_suggestions(self, response, *, expect_needs_clinician=False):
        self.assertEqual(response.status_code, 200, response.get_json())
        data = response.get_json()
        block = data.get("exercise_suggestions")
        self.assertIsInstance(block, dict)
        suggestions = block.get("suggestions") or []
        self.assertGreaterEqual(len(suggestions), 1)
        if expect_needs_clinician:
            statuses = {item.get("status") for item in suggestions}
            self.assertIn("Needs clinician decision", statuses)

    def test_grades_confirmed_unconfirmed_and_unknown(self):
        for grade in (0, 1, 2, 3, 4):
            case_id = self._insert_case(case_id=f"c-conf-{grade}", ai_grade=grade)
            resp = self._draft(case_id, {"doctor_grade": grade, "doctor_note": "confirmed"})
            self._assert_ok_with_suggestions(
                resp,
                expect_needs_clinician=(grade == 0),
            )
            if grade == 0:
                data = resp.get_json()
                statuses = {s["status"] for s in data["exercise_suggestions"]["suggestions"]}
                self.assertEqual(statuses, {"Needs clinician decision"})

        for grade in (0, 1, 2, 3, 4):
            case_id = self._insert_case(case_id=f"c-unconf-{grade}", ai_grade=grade)
            resp = self._draft(case_id, {})
            self._assert_ok_with_suggestions(resp)

        for grade in (0, 1, 2, 3, 4):
            case_id = self._insert_case(case_id=f"c-note-{grade}", ai_grade=grade)
            resp = self._draft(case_id, {"doctor_note": "note only"})
            self._assert_ok_with_suggestions(resp)

        unk = self._insert_case(case_id="c-unk", ai_grade=None)
        resp = self._draft(unk, {})
        self._assert_ok_with_suggestions(resp, expect_needs_clinician=True)
        data = resp.get_json()
        statuses = {s["status"] for s in data["exercise_suggestions"]["suggestions"]}
        self.assertEqual(statuses, {"Needs clinician decision"})

        resp = self._draft(unk, {"doctor_grade": 0, "doctor_note": "force 0"})
        self._assert_ok_with_suggestions(resp, expect_needs_clinician=True)


if __name__ == "__main__":
    unittest.main()
