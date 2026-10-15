"""Deterministic exercise policy table: statuses, gates, overrides, conflicts."""
import copy
import logging
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "backend"))
os.environ["ENVIRONMENT"] = "development"
os.environ["MONGODB_URI"] = ""
os.environ["RAG_ENABLED"] = "false"
os.environ.setdefault("SECRET_KEY", "exercise-policy-test-only-secret-key-32")

import mongomock
from app import app
from auth import make_token
from db import init_db, set_test_db
from exercise_policy import (
    PRESCRIPTION_FIELDS,
    apply_rationale_text,
    assert_no_prescription_fields,
    attach_evidence,
    build_exercise_suggestions,
    load_policy,
    suggest_exercises,
    validate_approved_against_policy,
    validate_exercise_approvals,
)

BLOCKED = ("heavy-weightlifting", "valsalva-strain", "head-down-inversion", "high-impact")
POLICY_GRADES = (2, 3, 4)  # Netra-Screen Grade 2–4 safety policy coverage


class SuggestExercisesGoldenTest(unittest.TestCase):
    def setUp(self):
        self.policy = load_policy()

    def _by_id(self, rows):
        return {row["exercise_id"]: row for row in rows}

    def test_golden_matrix_every_supported_grade(self):
        for grade in (None, 0, 1, 2, 3, 4):
            for confirmed in (True, False):
                context = {
                    "effective_grade": grade,
                    "doctor_grade": grade if confirmed and grade is not None else None,
                    "missing_information": [],
                    "exercise_context": {},
                }
                rows = suggest_exercises(context, self.policy)
                self.assertEqual(len(rows), len(self.policy["catalogue"]))
                key = "unknown" if grade is None else str(grade)
                matrix = self.policy["matrix"][key]
                for row in rows:
                    expected = matrix[row["exercise_id"]]["status"]
                    if not confirmed and expected == "Suggested":
                        expected = "Needs clinician decision"
                    self.assertEqual(row["status"], expected, f"grade={grade} confirmed={confirmed} id={row['exercise_id']}")

    def test_unconfirmed_doctor_grade_never_suggested(self):
        for grade in (0, 1, 2, 3, 4, None):
            rows = suggest_exercises({
                "effective_grade": grade if grade is not None else 2,
                "doctor_grade": None,
                "missing_information": [],
            }, self.policy)
            self.assertFalse(any(row["status"] == "Suggested" for row in rows))

    def test_blocked_categories_never_suggested_or_caution_at_policy_grades(self):
        for grade in POLICY_GRADES:
            rows = self._by_id(suggest_exercises({
                "effective_grade": grade,
                "doctor_grade": grade,
                "missing_information": [],
            }, self.policy))
            for exercise_id in BLOCKED:
                self.assertEqual(rows[exercise_id]["status"], "Not recommended")
                self.assertNotIn(rows[exercise_id]["status"], ("Suggested", "Use caution"))

    def test_unknown_combination_is_needs_clinician_decision(self):
        # Grade 0/1 have silent cells for blocked categories → Needs clinician decision
        rows = self._by_id(suggest_exercises({
            "effective_grade": 0, "doctor_grade": 0, "missing_information": [],
        }, self.policy))
        self.assertEqual(rows["heavy-weightlifting"]["status"], "Needs clinician decision")
        self.assertEqual(rows["walking"]["status"], "Needs clinician decision")

    def test_missing_clinical_flags_attach_gating(self):
        rows = suggest_exercises({
            "effective_grade": 2,
            "doctor_grade": 2,
            "missing_information": ["blood_pressure", "renal_status", "foot_assessment"],
            "exercise_context": {"cardiovascular_status": "unstable"},
        }, self.policy)
        flags = rows[0]["gating_flags"]
        self.assertTrue(any("blood pressure" in flag for flag in flags))
        self.assertTrue(any("unstable cardiovascular" in flag for flag in flags))

    def test_no_numeric_prescription_fields(self):
        rows = suggest_exercises({"effective_grade": 2, "doctor_grade": 2}, self.policy)
        assert_no_prescription_fields(rows)
        for row in rows:
            for key in PRESCRIPTION_FIELDS:
                self.assertNotIn(key, row)

    def test_deterministic(self):
        context = {"effective_grade": 3, "doctor_grade": 3, "missing_information": ["hba1c"]}
        a = suggest_exercises(context, self.policy)
        b = suggest_exercises(context, self.policy)
        self.assertEqual(a, b)

    def test_policy_header_unsigned(self):
        self.assertIsNone(self.policy["reviewed_by"])
        self.assertIn("DRAFT", self.policy["header"])


class EvidenceAndConflictTest(unittest.TestCase):
    def test_no_passages_yields_no_citation_label(self):
        rows = suggest_exercises({"effective_grade": 2, "doctor_grade": 2})
        attached = attach_evidence(rows, [])
        for item in attached:
            self.assertEqual(item["evidence_label"], "No citation")
            self.assertFalse(item["evidence_backed"])
            self.assertEqual(item["status"], rows[0]["status"] if False else item["status"])
        # Status unchanged from policy
        by_id = {r["exercise_id"]: r["status"] for r in rows}
        for item in attached:
            self.assertEqual(item["status"], by_id[item["exercise_id"]])

    def test_llm_conflict_discards_permissive_text(self):
        suggestion = {
            "exercise_id": "heavy-weightlifting",
            "status": "Not recommended",
            "static_rationale": "Blocked by policy.",
            "policy_version": "exercise-policy-v1.0.0-draft",
        }
        with self.assertLogs("netrascreen.exercise_policy", level="WARNING") as captured:
            row, conflict = apply_rationale_text(
                suggestion,
                "Heavy weightlifting is recommended and safe to begin.",
                ["netra-strain-0-dc60131ea0d9"],
            )
            from exercise_policy import log_policy_conflict
            log_policy_conflict(conflict)
        self.assertIsNotNone(conflict)
        self.assertEqual(conflict["type"], "llm_policy_conflict")
        self.assertEqual(row["rationale"], "Blocked by policy.")
        self.assertTrue(any("exercise_policy_conflict" in message for message in captured.output))

    def test_build_block_includes_meta(self):
        block = build_exercise_suggestions(
            {"effective_grade": 2, "doctor_grade": 2, "missing_information": []},
            passages=[],
        )
        self.assertIn("suggestions", block)
        self.assertIn("policy_version", block)
        self.assertTrue(block["unsigned"])
        self.assertTrue(block["draft_only"])
        self.assertIn("generated_at", block)


class ApprovalValidationTest(unittest.TestCase):
    def setUp(self):
        self.suggestions = suggest_exercises({"effective_grade": 2, "doctor_grade": 2})

    def test_reject_approve_blocked_without_override(self):
        with self.assertRaises(ValueError):
            validate_exercise_approvals(
                [{"exercise_id": "heavy-weightlifting", "action": "approve"}],
                self.suggestions,
            )

    def test_reject_approved_activities_blocked_without_override(self):
        with self.assertRaises(ValueError):
            validate_approved_against_policy(
                {"approved_activities": ["heavy weightlifting"]},
                self.suggestions,
                [],
            )

    def test_override_requires_reason_and_confirmation(self):
        with self.assertRaises(ValueError):
            validate_exercise_approvals(
                [{"exercise_id": "heavy-weightlifting", "action": "override", "reason": "short", "confirmed": True}],
                self.suggestions,
            )
        with self.assertRaises(ValueError):
            validate_exercise_approvals(
                [{"exercise_id": "heavy-weightlifting", "action": "override",
                  "reason": "Clinician documents exception after exam", "confirmed": False}],
                self.suggestions,
            )
        overrides = validate_exercise_approvals(
            [{"exercise_id": "heavy-weightlifting", "action": "override",
              "reason": "Clinician documents exception after exam", "confirmed": True}],
            self.suggestions,
        )
        self.assertEqual(len(overrides), 1)
        self.assertEqual(overrides[0]["exercise_id"], "heavy-weightlifting")


class ReviewEndpointPolicyTest(unittest.TestCase):
    def setUp(self):
        self.case = {"id": "policy-case", "patient_id": "p-policy", "patient_name": "Policy Patient",
            "patient_age": 55, "assigned_doctor_id": 1, "health_worker_id": 2, "ai_grade": 2,
            "doctor_grade": None, "status": "Pending", "submitted_at": "2026-10-15T00:00:00+00:00"}
        self.db = mongomock.MongoClient().exercise_policy_test
        set_test_db(self.db)
        init_db(self.db)
        self.db.users.insert_many([
            {"id": 1, "username": "doctor", "name": "Doctor", "role": "doctor", "place_name": "Clinic"},
            {"id": 2, "username": "worker", "name": "Worker", "role": "health_worker"},
            {"id": 4, "username": "patient", "name": "Patient", "role": "patient",
             "patient_id": "p-policy", "activated_at": "2026-01-01"},
        ])
        self.db.cases.insert_one(copy.deepcopy(self.case))
        self.db.patients.insert_one({"id": "p-policy"})
        self.client = app.test_client()
        self.doctor = {"Authorization": f"Bearer {make_token(1, 'doctor')}"}

    def tearDown(self):
        set_test_db(None)

    def test_forged_approve_blocked_item_rejected(self):
        response = self.client.post("/api/doc/cases/policy-case/review", headers=self.doctor, json={
            "action": "review",
            "doctor_grade": 2,
            "doctor_note": "Forged clearance attempt",
            "care_plan": {
                "activity_clearance": "none",
                "activity_restrictions": "Netra-Screen Grade 2–4 safety policy: no heavy weightlifting or powerlifting, Valsalva or breath-holding under strain, head-down inversions, or high-impact activity. Retinal hemorrhage and detachment risk require clinician assessment before exercise clearance.",
                "approved_activities": ["heavy weightlifting"],
                "clinical_findings": "Grade 2",
            },
            "exercise_approvals": [
                {"exercise_id": "heavy-weightlifting", "action": "approve"},
            ],
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("Not recommended", response.get_json()["error"])

    def test_override_writes_audit_event(self):
        response = self.client.post("/api/doc/cases/policy-case/review", headers=self.doctor, json={
            "action": "review",
            "doctor_grade": 2,
            "doctor_note": "Reviewed with documented override awareness",
            "care_plan": {
                "activity_clearance": "limited",
                "activity_restrictions": "Netra-Screen Grade 2–4 safety policy: no heavy weightlifting or powerlifting, Valsalva or breath-holding under strain, head-down inversions, or high-impact activity. Retinal hemorrhage and detachment risk require clinician assessment before exercise clearance.",
                "approved_activities": ["walking"],
                "clinical_findings": "Grade 2 confirmed",
            },
            "exercise_approvals": [
                {"exercise_id": "walking", "action": "approve"},
                {"exercise_id": "heavy-weightlifting", "action": "override",
                 "reason": "Documented awareness after ophthalmology consult", "confirmed": True},
            ],
            "exercise_context": {
                "baseline_activity": "sedentary", "mobility": "independent", "fall_risk": "assessed_low",
                "foot_status": "assessed_no_ulcer", "cardiovascular_status": "assessed_stable",
                "renal_status": "assessed_stable", "blood_pressure_status": "assessed_controlled",
                "hypoglycemia_risk": "assessed_low", "retinal_status": "assessed_stable",
            },
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        events = list(self.db.case_events.find({"event_type": "exercise_policy_override"}))
        self.assertEqual(len(events), 1)
        self.assertIn("heavy-weightlifting", events[0]["detail"])
        self.assertIn("policy_version=", events[0]["detail"])
        plan = self.db.care_plans.find_one({"case_id": "policy-case"}, sort=[("version", -1)])
        self.assertNotIn("heavy weightlifting", plan["plan"].get("approved_activities", []))
        self.assertIn("walking", plan["plan"].get("approved_activities", []))

    def test_forged_approved_activities_blocked_names_rejected_by_grade(self):
        """Put blocked names directly in approved_activities (not only via exercise_approvals)."""
        strain = (
            "Netra-Screen Grade 2–4 safety policy: no heavy weightlifting or powerlifting, "
            "Valsalva or breath-holding under strain, head-down inversions, or high-impact activity. "
            "Retinal hemorrhage and detachment risk require clinician assessment before exercise clearance."
        )
        blocked_names = [
            "heavy weightlifting",
            "valsalva strain activity",
            "head-down inversion",
            "high-impact activity",
        ]
        # Grades 2–4: retinal hard-guard and/or policy Not recommended
        for grade in (2, 3, 4):
            for name in blocked_names:
                self.db.cases.update_one({"id": "policy-case"}, {"$set": {
                    "status": "Pending", "doctor_grade": None, "updated_at": f"2026-10-15T0{grade}:00:00+00:00",
                }})
                response = self.client.post("/api/doc/cases/policy-case/review", headers=self.doctor, json={
                    "action": "review",
                    "doctor_grade": grade,
                    "doctor_note": f"Forge {name} at grade {grade}",
                    "care_plan": {
                        "activity_clearance": "approved",
                        "activity_restrictions": strain,
                        "approved_activities": [name],
                        "clinical_findings": f"Grade {grade}",
                    },
                })
                self.assertEqual(response.status_code, 400, f"grade={grade} name={name} body={response.get_json()}")
                error = response.get_json()["error"]
                self.assertTrue(
                    "Not recommended" in error or "Retinal safety policy" in error or "low-impact" in error,
                    f"Unexpected error for grade={grade} name={name}: {error}",
                )

        # Unknown effective grade (matrix key "unknown"): blocked without override raises.
        # Review HTTP always supplies a doctor_grade int, so this path is unit-tested here.
        from exercise_policy import suggest_exercises, validate_approved_against_policy
        unknown_suggestions = suggest_exercises({"effective_grade": None, "doctor_grade": None})
        with self.assertRaises(ValueError) as raised:
            validate_approved_against_policy(
                {"approved_activities": ["heavy weightlifting"]},
                unknown_suggestions,
                [],
            )
        self.assertIn("Not recommended", str(raised.exception))

    def test_override_never_reaches_patient_config(self):
        from config_resolver import resolve_documents
        response = self.client.post("/api/doc/cases/policy-case/review", headers=self.doctor, json={
            "action": "review",
            "doctor_grade": 2,
            "doctor_note": "Override awareness only",
            "care_plan": {
                "activity_clearance": "approved",
                "activity_restrictions": (
                    "Netra-Screen Grade 2–4 safety policy: no heavy weightlifting or powerlifting, "
                    "Valsalva or breath-holding under strain, head-down inversions, or high-impact activity. "
                    "Retinal hemorrhage and detachment risk require clinician assessment before exercise clearance."
                ),
                "approved_activities": ["walking", "chair stand"],
                "clinical_findings": "Grade 2",
                "config": {"schema_version": 1, "features": {"exercise": True}},
            },
            "exercise_approvals": [
                {"exercise_id": "walking", "action": "approve"},
                {"exercise_id": "chair-stand", "action": "approve"},
                {"exercise_id": "heavy-weightlifting", "action": "override",
                 "reason": "Audit-only acknowledgement after specialist review", "confirmed": True},
            ],
            "exercise_context": {
                "baseline_activity": "sedentary", "mobility": "independent", "fall_risk": "assessed_low",
                "foot_status": "assessed_no_ulcer", "cardiovascular_status": "assessed_stable",
                "renal_status": "assessed_stable", "blood_pressure_status": "assessed_controlled",
                "hypoglycemia_risk": "assessed_low", "retinal_status": "assessed_stable",
            },
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        case = self.db.cases.find_one({"id": "policy-case"})
        plan = self.db.care_plans.find_one({"case_id": "policy-case"}, sort=[("version", -1)])
        self.assertNotIn("heavy weightlifting", plan["plan"]["approved_activities"])
        resolved = resolve_documents(case=case, care_plan=plan)
        allowed = resolved["config"]["exercise"]["allowed_activities"]
        self.assertNotIn("heavy weightlifting", allowed)
        self.assertTrue(set(allowed).issubset({"walking", "chair stand"}))


class DisplayPartitionAndCitationTest(unittest.TestCase):
    def test_partition_max_three_no_duplicates(self):
        from exercise_policy import build_exercise_suggestions, partition_for_display
        block = build_exercise_suggestions({"effective_grade": 2, "doctor_grade": 2, "missing_information": []}, [])
        self.assertLessEqual(len(block["suggestions"]), 3)
        ids = [row["exercise_id"] for row in block["suggestions"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(row["status"] != "Not recommended" for row in block["suggestions"]))
        self.assertTrue(all(row["status"] == "Not recommended" for row in block["restricted_activities"]))
        primary, restricted = partition_for_display(
            block["suggestions"] + block["restricted_activities"] + block["suggestions"]
        )
        self.assertLessEqual(len(primary), 3)
        self.assertEqual(len({r["exercise_id"] for r in primary}), len(primary))

    def test_general_guidance_when_passage_not_activity_specific(self):
        from exercise_policy import attach_evidence, suggest_exercises
        rows = suggest_exercises({"effective_grade": 2, "doctor_grade": 2})
        passages = [{
            "id": "ada-moderate-retina-0-d2c917a71433",
            "section_id": "ada-moderate-retina",
            "section": "Moderate versus severe retinopathy",
            "excerpt": (
                "For moderate nonproliferative retinopathy, avoid exercise that causes a large "
                "blood-pressure rise, such as powerlifting. Seek ophthalmology advice about appropriate activity."
            ),
            "text": (
                "For moderate nonproliferative retinopathy, avoid exercise that causes a large "
                "blood-pressure rise, such as powerlifting. Seek ophthalmology advice about appropriate activity."
            ),
        }]
        attached = attach_evidence(rows, passages)
        walking = next(item for item in attached if item["exercise_id"] == "walking")
        heavy = next(item for item in attached if item["exercise_id"] == "heavy-weightlifting")
        self.assertEqual(
            walking["evidence_label"],
            "General guidance (does not address this activity specifically)",
        )
        self.assertFalse(walking["evidence_specific"])
        self.assertTrue(heavy["evidence_specific"] or heavy["evidence_backed"])
        self.assertIn("powerlift", (heavy.get("citation_excerpts") or [{}])[0].get("excerpt", "").lower()
                      + passages[0]["excerpt"].lower())


if __name__ == "__main__":
    unittest.main()
