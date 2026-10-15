"""Clinical draft isolation, evidence boundary, safety and doctor sign-off contracts."""
import copy
import datetime as dt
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
os.environ.setdefault("SECRET_KEY", "clinical-rag-test-only-secret-key")

import mongomock
from app import app
from auth import make_token
from care_rag import (generate_care_plan_options, clinical_context, effective_grade,
                      retrieve_clinical_context, validate_retinal_activity, STRAIN_RESTRICTION)
from db import init_db, set_test_db
from rag_indexer import load_passages, corpus_version, chunk_text


class ClinicalRagTest(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"GEMINI_API_KEY": "", "NOTIFICATIONS_ENABLED": "false"})
        self.env.start()
        self.db = mongomock.MongoClient().clinical_rag_test
        set_test_db(self.db)
        init_db(self.db)
        self.db.users.insert_many([
            {"id": 1, "username": "doctor", "name": "Doctor", "role": "doctor", "place_name": "Test clinic"},
            {"id": 2, "username": "other-doctor", "role": "doctor"},
            {"id": 3, "username": "worker", "name": "Worker", "role": "health_worker", "place_name": "Test clinic"},
            {"id": 4, "username": "patient", "name": "Patient", "role": "patient",
             "patient_id": "p1", "activated_at": "2026-01-01"},
        ])
        self.case = {"id": "c1", "patient_id": "p1", "assigned_doctor_id": 1,
            "health_worker_id": 3, "patient_name": "Synthetic Patient", "patient_age": 58,
            "ai_grade": 3, "doctor_grade": None, "status": "Pending",
            "submitted_at": "2026-10-01T00:00:00+00:00", "updated_at": "2026-10-01T00:00:00+00:00"}
        self.db.cases.insert_one(copy.deepcopy(self.case))
        self.db.patients.insert_one({"id": "p1"})
        self.client = app.test_client()
        self.doctor = self.headers(1, "doctor")
        self.url = "/api/doc/cases/c1/generate-ai-draft"

    def tearDown(self):
        set_test_db(None)
        self.env.stop()

    def headers(self, ident, role):
        return {"Authorization": f"Bearer {make_token(ident, role)}"}

    def draft(self):
        response = self.client.post(self.url, headers=self.doctor,
                                    json={"doctor_grade": 3, "doctor_note": "Reviewed retinal findings"})
        self.assertEqual(response.status_code, 200, response.json)
        return response.json

    def approve(self, draft, **extra):
        option = draft["options"][0]
        data = {"action": "review", "doctor_grade": 3, "doctor_note": "Reviewed retinal findings",
                "suggestion_option_id": option["id"], "suggestion_draft_id": draft["draft_id"],
                "care_plan": option["plan"], "approve_care_plan": True, **extra}
        with patch("app.notify_review_completed"):
            return self.client.post("/api/doc/cases/c1/review", json=data, headers=self.doctor)

    def test_corpus_is_versioned_and_has_all_requested_sources(self):
        rows = load_passages()
        self.assertEqual(len({p["metadata"]["source"] for p in rows}), 6)
        self.assertEqual(len({p["id"] for p in rows}), len(rows))
        self.assertEqual(corpus_version(rows), corpus_version(load_passages()))
        for row in rows:
            self.assertLessEqual(len(row["text"]), 550)
            self.assertTrue(row["metadata"]["reviewed_at"])
            self.assertIn(row["metadata"]["kind"], ("guideline_summary", "local_policy"))
        chunks = list(chunk_text("word " * 500))
        self.assertGreater(len(chunks), 2)
        self.assertTrue(all(len(c) <= 550 for c in chunks))

    def test_retrieval_has_mandatory_safety_and_diverse_guidelines(self):
        with patch("care_rag.query_index", side_effect=RuntimeError("unavailable")):
            for grade in range(5):
                passages = retrieve_clinical_context(grade, ["walking"])
                self.assertEqual(len(passages), 4)
                self.assertEqual(len({p["source_id"] for p in passages}), 4)
                self.assertTrue(all(p["retrieval_engine"] == "curated_lexical_fallback" for p in passages))
            self.assertEqual(retrieve_clinical_context(2)[0]["section_id"], "ada-moderate-retina")
            self.assertEqual(retrieve_clinical_context(4)[0]["section_id"], "ada-retinopathy")

    def test_unavailable_corpus_fails_closed(self):
        with patch("care_rag.load_passages", side_effect=ValueError("missing")):
            response = self.client.post(self.url, headers=self.doctor, json={})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.db.care_plan_drafts.count_documents({}), 0)

    def test_all_grades_return_schema_valid_cited_drafts_without_clearance(self):
        for grade in range(5):
            draft = generate_care_plan_options({"ai_grade": grade}, [])
            self.assertEqual(len(draft["options"]), 3)
            self.assertTrue(draft["draft_only"])
            for option in draft["options"]:
                plan = option["plan"]
                self.assertEqual(plan["activity_clearance"], "none")
                self.assertEqual(plan["approved_activities"], [])
                self.assertNotIn("step_goal", plan)
                self.assertEqual(plan["prescription"], "")
                self.assertTrue(option["sources"])
                available_ids = {p["id"] for p in option["sources"]}
                self.assertTrue(set(option["citation_ids"]).issubset(available_ids))
                self.assertTrue(all(set(ids).issubset(available_ids) for ids in option["field_citations"].values()))
                if grade >= 2:
                    self.assertIn(STRAIN_RESTRICTION, plan["activity_restrictions"])

    def test_unknown_or_disagreeing_grade_never_downgrades_guard(self):
        self.assertIsNone(effective_grade({"ai_grade": True}))
        draft = generate_care_plan_options({}, [])
        self.assertEqual(draft["safety_audit"]["retinal_strain_risk_level"], "UNKNOWN")
        draft = generate_care_plan_options({"ai_grade": 4, "doctor_grade": 0}, [])
        self.assertEqual(draft["safety_audit"]["effective_grade"], 4)
        self.assertTrue(draft["safety_audit"]["grade_disagreement"])

    def test_missing_vitals_and_patient_measurements_are_not_invented(self):
        stamp = dt.datetime.now(dt.timezone.utc).isoformat()
        context, missing = clinical_context({**self.case, "patient_email": "private@example.com"}, [
            {"kind": "hba1c", "value": 8.4, "unit": "%", "recorded_at": stamp, "note": "PRIVATE"},
            {"kind": "glucose", "value": 123, "unit": "mg/dL", "recorded_at": "2020-01-01T00:00:00+00:00"},
        ])
        self.assertEqual(len(context["recent_measurements"]), 1)
        self.assertIn("clinician_verified_hba1c", missing)
        self.assertIn("blood_pressure", missing)
        self.assertIn("renal_status", missing)
        self.assertNotIn("private@example.com", str(context))
        self.assertNotIn("PRIVATE", str(context))

    def test_fabricated_or_unsafe_provider_response_is_discarded(self):
        unsafe = {"options": [{"id": "assessment", "plan": {"activity_clearance": "approved",
                   "approved_activities": ["heavy weightlifting"], "step_goal": 10000}}]}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-not-a-real-key"}), patch("care_rag._provider_generate", return_value=unsafe):
            draft = generate_care_plan_options(self.case, [])
        self.assertEqual(draft["generation_mode"], "deterministic_retrieval")
        self.assertEqual(draft["options"][0]["plan"]["activity_clearance"], "none")

    def test_provider_can_select_only_exact_evidence_backed_options(self):
        captured = []
        def generate(payload):
            captured.append(payload)
            return {"options": payload["eligible_options"][:2]}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-not-a-real-key"}), patch("care_rag._provider_generate", side_effect=generate):
            draft = generate_care_plan_options({**self.case, "doctor_note": "SECRET NOTE", "patient_mobile": "999"}, [])
        self.assertEqual(draft["generation_mode"], "gemini_evidence_constrained")
        self.assertEqual(len(draft["options"]), 2)
        self.assertNotIn("SECRET NOTE", str(captured))
        self.assertNotIn("patient_mobile", str(captured))

    def test_only_assigned_doctor_can_generate(self):
        self.assertEqual(self.client.post(self.url, json={}).status_code, 401)
        for ident, role, status in ((2, "doctor", 404), (3, "health_worker", 403), (4, "patient", 403)):
            response = self.client.post(self.url, json={}, headers=self.headers(ident, role))
            self.assertEqual(response.status_code, status)

    def test_invalid_generation_context_rejected(self):
        for data in ([], {"doctor_grade": True}, {"doctor_grade": 5}, {"doctor_note": []}, {"renal_status": "normal"}):
            self.assertEqual(self.client.post(self.url, json=data, headers=self.doctor).status_code, 400)

    def test_drafts_do_not_publish_patient_plans_or_configuration(self):
        patient = self.headers(4, "patient")
        before = self.client.get("/api/v1/patient/config", headers=patient).json
        draft = self.draft()
        self.assertEqual(self.db.care_plans.count_documents({}), 0)
        self.assertEqual(self.db.cases.find_one({"id": "c1"})["status"], "Pending")
        after = self.client.get("/api/v1/patient/config", headers=patient).json
        self.assertEqual(before["config"], after["config"])
        self.assertNotIn(draft["draft_id"], str(after))
        self.assertEqual(self.client.get("/api/v1/patient/cases", headers=patient).json["cases"], [])

    def test_approval_persists_only_edited_plan_with_evidence_audit(self):
        draft = self.draft()
        plan = {**draft["options"][0]["plan"], "nutrition_guidance": "Clinician-edited nutrition discussion"}
        response = self.approve(draft, care_plan=plan)
        self.assertEqual(response.status_code, 200, response.json)
        saved = self.db.care_plans.find_one({"case_id": "c1"})
        self.assertEqual(saved["plan"]["nutrition_guidance"], plan["nutrition_guidance"])
        self.assertEqual(saved["suggestion"]["draft_id"], draft["draft_id"])
        self.assertEqual(saved["suggestion"]["edits"]["nutrition_guidance"]["approved"], plan["nutrition_guidance"])
        self.assertTrue(saved["suggestion"]["sources"])
        patient_cases = self.client.get("/api/v1/patient/cases", headers=self.headers(4, "patient")).json["cases"]
        self.assertEqual(patient_cases[0]["care_plan"]["plan"]["nutrition_guidance"], plan["nutrition_guidance"])
        self.assertEqual(self.approve(draft).status_code, 400)

    def test_approval_cannot_be_skipped_forged_or_reused(self):
        draft = self.draft()
        for overrides in ({"approve_care_plan": False}, {"suggestion_draft_id": "missing"}, {"suggestion_option_id": "invented"}):
            self.assertEqual(self.approve(draft, **overrides).status_code, 400)
        self.assertEqual(self.db.care_plans.count_documents({}), 0)

    def test_changed_grade_notes_or_observations_require_new_draft(self):
        draft = self.draft()
        self.assertEqual(self.approve(draft, doctor_note="Changed note").status_code, 400)
        self.assertEqual(self.approve(draft, doctor_grade=2).status_code, 400)
        self.db.patient_entries.insert_one({"patient_id": "p1", "kind": "glucose", "value": 123,
            "unit": "mg/dL", "recorded_at": dt.datetime.now(dt.timezone.utc).isoformat()})
        self.assertEqual(self.approve(draft).status_code, 400)

    def test_expired_draft_rejected(self):
        draft = self.draft()
        self.db.care_plan_drafts.update_one({"id": draft["draft_id"]}, {"$set": {
            "expires_at": dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)}})
        self.assertEqual(self.approve(draft).status_code, 400)

    def test_corpus_change_invalidates_pending_draft(self):
        draft = self.draft()
        with patch("app.corpus_version", return_value="updated-guidelines"):
            self.assertEqual(self.approve(draft).status_code, 400)
        self.assertEqual(self.db.care_plans.count_documents({}), 0)

    def test_unsafe_clearance_cannot_be_saved_through_review_endpoint(self):
        draft = self.draft()
        plan = {**draft["options"][0]["plan"], "activity_clearance": "approved",
                "approved_activities": ["heavy weightlifting"]}
        response = self.approve(draft, care_plan=plan)
        self.assertEqual(response.status_code, 400, response.json)
        self.assertEqual(self.db.care_plans.count_documents({}), 0)

    def test_dangerous_doctor_edits_blocked_for_grades_two_to_four(self):
        for grade in (2, 3, 4):
            for activity in ("heavy weightlifting", "Valsalva", "head-down inversion", "jumping", "powerlifting"):
                with self.assertRaises(ValueError):
                    validate_retinal_activity({"doctor_grade": grade}, {
                        "activity_clearance": "approved", "approved_activities": [activity]})
            safe = {"activity_clearance": "limited", "approved_activities": ["walking"]}
            validate_retinal_activity({"doctor_grade": grade}, safe)
            self.assertIn(STRAIN_RESTRICTION, safe["activity_restrictions"])


if __name__ == "__main__":
    unittest.main()
