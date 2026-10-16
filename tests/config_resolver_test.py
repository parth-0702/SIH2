"""Pure resolver precedence and fail-safe contracts."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".test_deps"))
sys.path.insert(0, str(ROOT / "services" / "backend"))

import mongomock
from config_resolver import resolve_documents, resolve_patient_config
from exercise_videos import video_for_activity, _REVIEWED
from db import init_db


def template(key, config):
    return {"id": key + ":1", "key": key, "version": 1, "status": "active",
            "clinically_validated": True, "config": {"schema_version": 1, **config}}


class ConfigResolverTest(unittest.TestCase):
    def setUp(self):
        self.case = {"id": "case-1", "patient_id": "patient-1", "status": "Reviewed",
                     "doctor_grade": 3, "ai_grade": 0, "submitted_at": "2026-01-01"}
        self.plan = {"case_id": "case-1", "version": 2,
                     "plan": {"activity_clearance": "approved", "approved_activities": ["chair stand"],
                              "step_goal": 1500}}

    def test_doctor_profile_grade_global_precedence(self):
        global_t = template("global", {"ui": {"tab_order": ["home", "profile"]}})
        grade_t = template("grade", {"ui": {"tab_order": ["home", "eyes", "profile"]}})
        profile_t = template("profile", {"ui": {"hidden_tabs": ["eyes"]}})
        plan = {**self.plan, "plan": {**self.plan["plan"],
            "config": {"schema_version": 1, "ui": {"tab_order": ["home", "records", "profile"]}}}}
        result = resolve_documents(self.case, {"patient_id": "patient-1", "preferred_language": "gu",
            "text_scale": 1.3}, global_t, grade_t, profile_t, plan)
        self.assertEqual(result["config"]["ui"]["tab_order"], ["home", "records", "profile"])
        self.assertEqual(result["config"]["ui"]["hidden_tabs"], ["eyes"])
        self.assertEqual(result["config"]["profile"]["preferred_language"], "gu")
        self.assertEqual(result["config"]["doctor_plan"]["step_goal"], 1500)
        self.assertEqual(result["provenance"]["ui"]["layer"], "doctor_plan")

    def test_explicit_restriction_and_doctor_clearance_both_required(self):
        blocked = resolve_documents(self.case, None,
            template("global", {"features": {"exercise": False}}),
            template("grade", {"features": {"exercise": True}}), None, self.plan)
        self.assertFalse(blocked["config"]["features"]["exercise"])
        self.assertTrue(resolve_documents(self.case, care_plan=self.plan)["config"]["features"]["exercise"])
        self.assertFalse(resolve_documents(self.case, care_plan={"plan": {"activity_clearance": "none"}})
                         ["config"]["features"]["exercise"])

    def test_unvalidated_or_missing_templates_use_fallback(self):
        unvalidated = template("grade", {"features": {"meal_logging": False}})
        unvalidated["clinically_validated"] = False
        result = resolve_documents(self.case, grade_template=unvalidated)
        self.assertTrue(result["config"]["features"]["meal_logging"])
        self.assertFalse(result["config"]["features"]["exercise"])

    def test_doctor_grade_only_and_stable_version(self):
        db = mongomock.MongoClient().resolver_test
        init_db(db)
        db.cases.insert_one({**self.case, "doctor_grade": None})
        db.care_templates.insert_one({**template("grade_zero", {"ui": {"hidden_tabs": ["activity"]}}),
                                      "scope": "grade", "grade": 0})
        first = resolve_patient_config("patient-1", db=db)
        self.assertEqual(first["config"]["ui"]["hidden_tabs"], [])
        self.assertEqual(first["config_version"], resolve_patient_config("patient-1", db=db)["config_version"])
        db.cases.update_one({"id": "case-1"}, {"$set": {"doctor_grade": 0}})
        changed = resolve_patient_config("patient-1", db=db)
        self.assertEqual(changed["config"]["ui"]["hidden_tabs"], ["activity"])
        self.assertNotEqual(first["config_version"], changed["config_version"])

    def test_patient_specific_videos_follow_latest_plan_and_clearance(self):
        db = mongomock.MongoClient().video_test
        init_db(db)
        db.cases.insert_many([self.case, {**self.case, "id": "case-2", "patient_id": "patient-2"}])
        db.care_plans.insert_many([
            {"case_id": "case-1", "version": 1, "plan": {"activity_clearance": "approved",
                "approved_activities": ["walking", "chair stand"]}},
            {"case_id": "case-2", "version": 1, "plan": {"activity_clearance": "approved",
                "approved_activities": ["seated exercise"]}},
        ])
        a = resolve_patient_config("patient-1", db=db)["config"]
        b = resolve_patient_config("patient-2", db=db)["config"]
        self.assertEqual(set(a["exercise"]["allowed_activities"]), {"walking", "chair stand"})
        self.assertEqual(set(a["exercise"]["videos"]), {"chair stand"})
        self.assertEqual(set(b["exercise"]["videos"]), {"seated exercise"})
        db.care_plans.insert_one({"case_id": "case-1", "version": 2,
            "plan": {"activity_clearance": "approved", "approved_activities": ["walking"]}})
        changed = resolve_patient_config("patient-1", db=db)
        self.assertEqual(changed["config"]["exercise"]["videos"], {})
        self.assertNotEqual(a, changed["config"])
        db.care_plans.insert_one({"case_id": "case-1", "version": 3,
            "plan": {"activity_clearance": "none", "approved_activities": []}})
        withdrawn = resolve_patient_config("patient-1", db=db)["config"]
        self.assertFalse(withdrawn["features"]["exercise"])
        self.assertEqual(withdrawn["exercise"]["allowed_activities"], [])

    def test_changed_assessment_requires_review_and_bad_video_falls_back(self):
        case = {**self.case, "exercise_context": {"mobility": "reduced"}}
        plan = {**self.plan, "exercise_assessment": {"mobility": "independent"}}
        resolved = resolve_documents(case, care_plan=plan)["config"]
        self.assertTrue(resolved["exercise"]["review_needed"])
        self.assertFalse(resolved["features"]["exercise"])
        self.assertEqual(resolved["exercise"]["videos"], {})
        self.assertTrue(resolve_documents(case, care_plan=self.plan)["config"]["exercise"]["review_needed"])
        self.assertIsNone(video_for_activity("walking"))
        self.assertIsNone(video_for_activity("mystery movement"))
        original = _REVIEWED["chair-stand"]["video_id"]
        try:
            _REVIEWED["chair-stand"]["video_id"] = "https://bad.example/"
            self.assertIsNone(video_for_activity("chair stand"))
        finally:
            _REVIEWED["chair-stand"]["video_id"] = original


if __name__ == "__main__":
    unittest.main()
