"""Age/grade/risk matching and doctor-approved publication for exercise candidates."""
import copy
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "backend"))
os.environ["ENVIRONMENT"] = "development"
os.environ["MONGODB_URI"] = ""
os.environ["RAG_ENABLED"] = "false"
os.environ.setdefault("SECRET_KEY", "exercise-test-only-secret-key-32-bytes")
import mongomock
from app import app
from auth import make_token
from db import init_db, set_test_db
from exercise_recommendations import exercise_options, validate_exercise_context, validate_exercise_selection

ASSESSED = {"baseline_activity": "sedentary", "mobility": "independent", "fall_risk": "assessed_low",
    "foot_status": "assessed_no_ulcer", "cardiovascular_status": "assessed_stable",
    "renal_status": "assessed_stable", "blood_pressure_status": "assessed_controlled",
    "hypoglycemia_risk": "assessed_low", "retinal_status": "assessed_stable"}


class ExerciseRecommendationsTest(unittest.TestCase):
    def setUp(self):
        self.case = {"id": "exercise-case", "patient_id": "p1", "patient_name": "Synthetic patient", "patient_age": 70,
            "assigned_doctor_id": 1, "health_worker_id": 2, "ai_grade": 3, "doctor_grade": None,
            "status": "Pending", "submitted_at": "2026-10-15T00:00:00+00:00"}
        self.db = mongomock.MongoClient().exercise_test
        set_test_db(self.db)
        init_db(self.db)
        self.db.users.insert_many([
            {"id": 1, "username": "doctor", "name": "Doctor", "role": "doctor", "place_name": "Test clinic"},
            {"id": 2, "username": "worker", "name": "Worker", "role": "health_worker"},
            {"id": 3, "username": "other", "name": "Other", "role": "doctor"},
            {"id": 4, "username": "patient", "name": "Patient", "role": "patient", "patient_id": "p1", "activated_at": "2026-01-01"},
        ])
        self.db.cases.insert_one(copy.deepcopy(self.case))
        self.db.patients.insert_one({"id": "p1"})
        self.client = app.test_client()
        self.doctor = {"Authorization": f"Bearer {make_token(1, 'doctor')}"}
        self.url = "/api/doc/cases/exercise-case/exercise-options"

    def tearDown(self):
        set_test_db(None)

    def test_age_changes_priority_without_granting_clearance(self):
        adult = exercise_options({"patient_age": 35, "ai_grade": 1}, ASSESSED)
        older = exercise_options({"patient_age": 70, "ai_grade": 1}, ASSESSED)
        self.assertEqual(adult["options"][0]["name"], "walking")
        self.assertEqual(older["options"][0]["name"], "seated exercise")
        self.assertTrue(older["draft_only"])

    def test_grade_three_and_four_have_narrower_low_impact_candidates(self):
        lower = exercise_options({"patient_age": 35, "ai_grade": 1}, ASSESSED)
        self.assertEqual(sum(o["selectable"] for o in lower["options"]), 5)
        for grade in (3, 4):
            result = exercise_options({"patient_age": 70, "ai_grade": grade}, ASSESSED)
            self.assertEqual({o["name"] for o in result["options"] if o["selectable"]}, {"walking", "seated exercise"})
            self.assertIn("No heavy lifting", result["warnings"][0])

    def test_grade_disagreement_uses_higher_grade(self):
        result = exercise_options({"patient_age": 40, "ai_grade": 4, "doctor_grade": 0}, ASSESSED)
        self.assertEqual(result["effective_grade"], 4)
        self.assertEqual(sum(o["selectable"] for o in result["options"]), 2)

    def test_missing_factors_show_candidates_but_disable_selection(self):
        result = exercise_options(self.case)
        self.assertEqual(len(result["options"]), 5)
        self.assertEqual(len(result["missing_information"]), 9)
        self.assertFalse(any(o["selectable"] for o in result["options"]))

    def test_pediatric_unknown_age_and_unknown_grade_cannot_auto_select(self):
        for case in ({"patient_age": 16, "ai_grade": 0}, {"ai_grade": 0}, {"patient_age": 45}, {"patient_age": True, "ai_grade": 0}):
            self.assertFalse(any(o["selectable"] for o in exercise_options(case, ASSESSED)["options"]))

    def test_acute_and_unstable_conditions_withhold_all_candidates(self):
        for key, value in (("foot_status", "active_ulcer"), ("cardiovascular_status", "unstable"),
            ("blood_pressure_status", "uncontrolled"), ("renal_status", "specialist_review_needed"),
            ("hypoglycemia_risk", "recent_severe"), ("retinal_status", "active_symptoms"), ("retinal_status", "recent_procedure")):
            result = exercise_options(self.case, {**ASSESSED, key: value})
            self.assertTrue(result["hold_reasons"])
            self.assertFalse(any(o["selectable"] for o in result["options"]))

    def test_mobility_neuropathy_and_fall_risk_filter_catalog(self):
        for key, value in (("fall_risk", "high"), ("foot_status", "neuropathy")):
            result = exercise_options({"patient_age": 45, "ai_grade": 1}, {**ASSESSED, key: value})
            self.assertEqual({o["name"] for o in result["options"] if o["selectable"]}, {"seated exercise"})
        reduced = exercise_options({"patient_age": 45, "ai_grade": 1}, {**ASSESSED, "mobility": "reduced"})
        self.assertFalse(next(o for o in reduced["options"] if o["name"] == "walking")["selectable"])

    def test_invalid_or_invented_assessments_rejected(self):
        for value in (None, [], {"unknown_field": "normal"}, {"fall_risk": "probably fine"}):
            with self.assertRaises(ValueError):
                validate_exercise_context(value)

    def test_medication_risk_requires_written_glucose_safety_plan(self):
        context = {**ASSESSED, "hypoglycemia_risk": "medication_related"}
        plan = {"activity_clearance": "approved", "approved_activities": ["walking"]}
        with self.assertRaises(ValueError):
            validate_exercise_selection(self.case, plan, context)
        validate_exercise_selection(self.case, {**plan, "glucose_instructions": "Clinician-recorded safety plan"}, context)

    def test_catalog_endpoint_is_assigned_doctor_only_and_read_only(self):
        self.assertEqual(self.client.post(self.url, json={}).status_code, 401)
        for ident, role, expected in ((2, "health_worker", 403), (3, "doctor", 404), (4, "patient", 403)):
            response = self.client.post(self.url, json={}, headers={"Authorization": f"Bearer {make_token(ident, role)}"})
            self.assertEqual(response.status_code, expected)
        response = self.client.post(self.url, headers=self.doctor, json={"doctor_grade": 3, "exercise_context": ASSESSED})
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(self.db.care_plans.count_documents({}), 0)
        self.assertNotIn("exercise_context", self.db.cases.find_one({"id": self.case["id"]}))
        self.assertEqual(self.client.post(self.url, headers=self.doctor, json={"patient_age": 30}).status_code, 400)

    def review(self, context, activities=None):
        body = {"action": "review", "doctor_grade": 3, "exercise_context": context,
            "care_plan": {"activity_clearance": "approved", "approved_activities": activities or ["walking"]}}
        with patch("app.notify_review_completed"):
            return self.client.post("/api/doc/cases/exercise-case/review", headers=self.doctor, json=body)

    def test_final_review_rejects_incomplete_or_withheld_selection(self):
        for context, activities in (({}, ["walking"]), (ASSESSED, ["heavy weightlifting"]),
            ({**ASSESSED, "fall_risk": "high"}, ["walking"]), (ASSESSED, ["stationary cycling"])):
            self.assertEqual(self.review(context, activities).status_code, 400)
        self.assertEqual(self.db.care_plans.count_documents({}), 0)

    def test_approved_activities_and_assessment_reach_patient_only_after_save(self):
        patient = {"Authorization": f"Bearer {make_token(4, 'patient')}"}
        before = self.client.get("/api/v1/patient/config", headers=patient).json["config"]
        self.assertFalse(before["features"]["exercise"])
        response = self.review(ASSESSED)
        self.assertEqual(response.status_code, 200, response.json)
        plan = self.db.care_plans.find_one({"case_id": self.case["id"]})
        self.assertEqual(plan["exercise_assessment"], ASSESSED)
        self.assertEqual(self.db.cases.find_one({"id": self.case["id"]})["exercise_context"], ASSESSED)
        after = self.client.get("/api/v1/patient/config", headers=patient).json["config"]
        self.assertEqual(after["exercise"]["allowed_activities"], ["walking"])
        self.assertTrue(after["features"]["exercise"])

    def test_saved_review_response_and_history_preserve_notes_and_plans(self):
        first = self.review(ASSESSED)
        self.assertEqual(first.status_code, 200, first.json)
        self.assertEqual(first.json["care_plan"]["version"], 1)
        self.assertEqual(first.json["care_plan"]["author_name"], "Doctor")
        body = {"action": "review", "doctor_grade": 3, "doctor_note": "Follow-up clinical note",
                "care_plan": first.json["care_plan"]["plan"], "exercise_context": ASSESSED}
        with patch("app.notify_review_completed"):
            second = self.client.post("/api/doc/cases/exercise-case/review", headers=self.doctor, json=body)
            repeat = self.client.post("/api/doc/cases/exercise-case/review", headers=self.doctor, json=body)
        self.assertEqual(second.status_code, 200, second.json)
        self.assertEqual(second.json["care_plan"]["version"], 2)
        self.assertEqual(repeat.json["care_plan"]["version"], 2)
        history = self.client.get("/api/doc/cases/exercise-case/care-plan-history", headers=self.doctor)
        self.assertEqual(history.status_code, 200, history.json)
        self.assertEqual([plan["version"] for plan in history.json["plans"]], [2, 1])
        self.assertEqual(history.json["plans"][0]["review_snapshot"]["doctor_note"], "Follow-up clinical note")
        self.assertEqual(history.json["plans"][1]["review_snapshot"]["doctor_note"], "")
        self.assertEqual(history.json["plans"][1]["exercise_assessment"], ASSESSED)
        detail = self.client.get("/api/doc/cases/exercise-case", headers=self.doctor)
        self.assertEqual(detail.json["care_plan"]["version"], 2)

    def test_history_is_private_and_legacy_plans_remain_readable(self):
        url = "/api/doc/cases/exercise-case/care-plan-history"
        self.assertEqual(self.client.get(url).status_code, 401)
        for ident, role, status in ((2, "health_worker", 403), (3, "doctor", 404), (4, "patient", 403)):
            response = self.client.get(url, headers={"Authorization": f"Bearer {make_token(ident, role)}"})
            self.assertEqual(response.status_code, status)
        self.db.care_plans.insert_one({"case_id": self.case["id"], "version": 1,
            "plan": {"nutrition_guidance": "Historical saved advice"}, "author_id": 1,
            "created_at": "2026-01-01T00:00:00+00:00"})
        response = self.client.get(url, headers=self.doctor)
        self.assertEqual(response.json["plans"][0]["plan"]["nutrition_guidance"], "Historical saved advice")
        self.assertNotIn("review_snapshot", response.json["plans"][0])


if __name__ == "__main__":
    unittest.main()
