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
from personalized_draft_fixture import provider_fixture
from care_rag import PatientDraftUnavailable, validate_care_context


class ClinicalRagTest(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-key", "NOTIFICATIONS_ENABLED": "false"})
        self.env.start()
        self.provider = patch("care_rag._provider_generate", side_effect=provider_fixture)
        self.provider_mock = self.provider.start()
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

    def test_local_guidelines_never_call_provider(self):
        url = self.url + "?source=guidelines"
        self.assertEqual(self.client.post(url, json={}, headers=self.headers(2, "doctor")).status_code, 404)
        result = self.client.post(url, json={}, headers=self.doctor)
        self.assertEqual(result.status_code, 200, result.json)
        self.assertEqual(result.json["generation_mode"], "guideline_only")
        self.assertTrue(result.json["draft_only"])
        self.assertEqual(len({o["plan"]["nutrition_guidance"] for o in result.json["options"]}), 3)
        for option in result.json["options"]:
            self.assertTrue(option["sources"])
            self.assertEqual(option["plan"]["activity_clearance"], "none")
        self.provider_mock.assert_not_called()

    def test_unassessed_young_adult_local_draft(self):
        draft = generate_care_plan_options({**self.case, "patient_age": 20, "ai_grade": 3}, [], guidelines_only=True)
        self.assertEqual(len(draft["exercise_recommendations"]["missing_information"]), 9)
        for option in draft["options"]:
            plan = option["plan"]
            self.assertIn("grade 3", plan["clinical_findings"])
            self.assertIn("not confirmed", plan["clinical_findings"])
            self.assertIn("incomplete", plan["precautions"])
            self.assertIn("No clinic blood sugar result is on file", plan["glucose_instructions"])
            self.assertEqual(plan["activity_clearance"], "none")
            self.assertEqual(plan["approved_activities"], [])
            self.assertFalse(plan["follow_up_interval"] or plan["prescription"])

    def test_single_plan_for_doctor_workflow(self):
        for source in ("&source=guidelines", ""):
            response = self.client.post(self.url + "?plan=single" + source, headers=self.doctor, json={"doctor_grade": 3})
            self.assertEqual(response.status_code, 200)
            options = response.json["options"]
            self.assertEqual(len(options), 1)
            self.assertEqual(options[0]["title"], "Daily care plan")
            plan = options[0]["plan"]
            self.assertTrue(plan["nutrition_guidance"] and plan["glucose_instructions"])
            self.assertIn(STRAIN_RESTRICTION, plan["activity_restrictions"])
            self.assertEqual(plan["activity_clearance"], "none")
            self.assertEqual(plan["approved_activities"], [])
        self.assertEqual(len(self.provider_mock.call_args.args[0]["eligible_options"]), 1)

    def test_single_plan_fails_closed_on_unstructured_food_advice(self):
        def unclear(payload):
            result = provider_fixture(payload)
            result["options"][0]["plan"]["nutrition_guidance"] = "Discuss individual dietary preferences with the patient at a future visit."
            return result
        self.provider_mock.side_effect = unclear
        with self.assertRaises(PatientDraftUnavailable):
            generate_care_plan_options(self.case, [], single=True)

    def test_avoided_foods_are_separate_and_excluded(self):
        case = {**self.case, "care_context": {"food_preferences": ["dal"], "avoided_foods": ["Leafy vegetables"]}}
        context, _ = clinical_context(case, [])
        self.assertEqual(context["food_preferences"], ["dal"])
        self.assertEqual(context["avoided_foods"], ["Leafy vegetables"])
        draft = generate_care_plan_options(case, [], guidelines_only=True, single=True)
        self.assertNotIn("leafy vegetables", draft["options"][0]["plan"]["nutrition_guidance"].lower())
        with self.assertRaises(PatientDraftUnavailable):
            generate_care_plan_options(case, [], single=True)
        with self.assertRaises(ValueError):
            validate_care_context({"avoided_foods": "milk"})

    def test_food_choices_and_restrictions(self):
        for context in ({}, {"food_allergies": ["spinach"]}, {"renal_status": "specialist_review_needed"}):
            draft = generate_care_plan_options({**self.case, **context}, [], guidelines_only=True)
            for option in draft["options"]:
                text = option["plan"]["nutrition_guidance"]
                self.assertIn("Check first:", text)
                if context:
                    self.assertNotIn("Choose:", text)
                    self.assertIn("Until then:", text)
                else:
                    self.assertIn("Limit:", text)
                    self.assertIn("Choose:", text)
                self.assertFalse(option["plan"]["referral_instructions"])

    def tearDown(self):
        set_test_db(None)
        self.env.stop()
        self.provider.stop()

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
        self.assertEqual(len({p["metadata"]["source"] for p in rows}), 13)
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

    def test_patient_evidence_reaches_provider_and_review(self):
        case = {"ai_grade": 3, "exercise_context": {"foot_status": "active_ulcer",
                "renal_status": "specialist_review_needed"}, "care_context": {"food_preferences": ["dal"]}}
        with patch("care_rag.query_index", return_value=list(reversed(load_passages()))):
            draft = generate_care_plan_options(case, [])
        sources = self.provider_mock.call_args.args[0]["retrieved_passages"]
        self.assertEqual({p["section_id"] for p in sources}, {
            "ada-retinopathy", "ada-plate", "who-movement", "icmr-food",
            "ada-glucose-monitoring", "rssdi-mnt", "nin-diet", "nin-ifct", "iwgdf-foot", "kdigo-ckd", "aao-retina"})
        for option in draft["options"]:
            self.assertEqual(option["sources"], sources)
            self.assertEqual(option["field_citations"]["glucose_instructions"],
                             [p["id"] for p in sources if p["section_id"] == "ada-glucose-monitoring"])

    def test_unknown_findings_do_not_imply_comorbidities(self):
        sources = retrieve_clinical_context(None, context={"dietary_pattern": "unknown"})
        self.assertEqual([p["section_id"] for p in sources], [
            "ada-assessment", "ada-plate", "who-movement", "icmr-food", "ada-glucose-monitoring", "rssdi-mnt", "nin-diet"])

    def test_old_vector_index_uses_current_corpus_for_monitoring(self):
        stale = [p for p in load_passages() if p["metadata"]["section_id"] != "ada-glucose-monitoring"]
        with patch("care_rag.query_index", return_value=stale):
            sources = retrieve_clinical_context(2, context={})
        glucose = next(p for p in sources if p["section_id"] == "ada-glucose-monitoring")
        self.assertEqual(glucose["retrieval_engine"], "curated_lexical_fallback")

    def test_missing_required_specialist_source_blocks_generation(self):
        rows = [p for p in load_passages() if p["metadata"]["section_id"] != "iwgdf-foot"]
        with patch("care_rag.load_passages", return_value=rows), self.assertRaises(ValueError):
            generate_care_plan_options({"exercise_context": {"foot_status": "neuropathy"}}, [])
        self.provider_mock.assert_not_called()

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
            with self.assertRaises(PatientDraftUnavailable):
                generate_care_plan_options(self.case, [])

    def test_provider_writes_personalized_fields_without_receiving_identifiers(self):
        captured = []
        def generate(payload):
            captured.append(payload)
            result = provider_fixture(payload)
            result["options"] = result["options"][:2]
            return result
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-not-a-real-key"}), patch("care_rag._provider_generate", side_effect=generate):
            draft = generate_care_plan_options({**self.case, "doctor_note": "SECRET NOTE", "patient_mobile": "999"}, [])
        self.assertEqual(draft["generation_mode"], "gemini_patient_specific")
        self.assertEqual(len(draft["options"]), 2)
        self.assertNotIn("SECRET NOTE", str(captured))
        self.assertNotIn("patient_mobile", str(captured))
        self.assertNotEqual(draft["options"][0]["plan"]["nutrition_guidance"], captured[0]["eligible_options"][0]["plan"]["nutrition_guidance"])

    def test_missing_key_or_provider_failure_never_substitutes_static_drafts(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            response = self.client.post(self.url, headers=self.doctor, json={})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json["code"], "personalized_ai_unavailable")
        self.assertEqual(self.db.care_plan_drafts.count_documents({}), 0)
        with patch("care_rag._provider_generate", side_effect=TimeoutError):
            with self.assertRaises(PatientDraftUnavailable):
                generate_care_plan_options(self.case, [])

    def test_partial_provider_schema_retains_server_owned_authorizations(self):
        def partial(payload):
            result = provider_fixture(payload)
            for option in result["options"]:
                option["plan"] = {k: option["plan"][k] for k in
                    ("nutrition_guidance", "activity_restrictions", "glucose_instructions", "precautions")}
                for key in ("title", "emphasis", "citation_ids"):
                    option.pop(key)
            return result
        with patch("care_rag._provider_generate", side_effect=partial):
            draft = generate_care_plan_options(self.case, [])
        for option in draft["options"]:
            self.assertEqual(option["plan"]["activity_clearance"], "none")
            self.assertEqual(option["plan"]["approved_activities"], [])
            self.assertIn(STRAIN_RESTRICTION, option["plan"]["activity_restrictions"])

    def test_single_regeneration_uses_feedback_not_a_static_fallback(self):
        calls = []
        def provider(payload):
            calls.append(copy.deepcopy(payload))
            return {"options": []} if len(calls) == 1 else provider_fixture(payload)
        with patch("care_rag._provider_generate", side_effect=provider):
            draft = generate_care_plan_options(self.case, [])
        self.assertEqual(len(calls), 2)
        self.assertIn("validation_feedback", calls[1])
        self.assertEqual(draft["generation_mode"], "gemini_patient_specific")

    def test_static_copy_unknown_citations_targets_and_ignored_age_are_rejected(self):
        def changed(payload, mutation):
            result = provider_fixture(payload)
            for option in result["options"]:
                mutation(option, payload)
            return result
        mutations = [
            lambda o,p: o["plan"].update(nutrition_guidance=p["eligible_options"][0]["plan"]["nutrition_guidance"]),
            lambda o,p: o["field_citations"].update(nutrition_guidance=["invented-source"]),
            lambda o,p: o["field_citations"].update(glucose_instructions=[
                row["id"] for row in p["retrieved_passages"] if row["section_id"] == "ada-plate"]),
            lambda o,p: o["plan"].update(nutrition_guidance="Eat exactly 1200 calories each day for your eyes."),
            lambda o,p: o.update(personalization=["clinical_notes_recorded"]),
            lambda o,p: o["plan"].update(activity_clearance="approved"),
            lambda o,p: o["plan"].update(glucose_instructions="Increase your insulin dose before beginning the planned physical activity."),
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation), patch("care_rag._provider_generate", side_effect=lambda p: changed(p, mutation)):
                with self.assertRaises(PatientDraftUnavailable):
                    generate_care_plan_options(self.case, [])

    def test_patient_context_changes_provider_inputs_and_returned_guidance(self):
        profiles = [
            {**self.case, "patient_age": 35, "ai_grade": 1, "care_context": {"dietary_pattern": "mixed"}},
            {**self.case, "patient_age": 75, "ai_grade": 1, "care_context": {"dietary_pattern": "vegan"}},
            {**self.case, "patient_age": 75, "ai_grade": 4, "exercise_context": {"renal_status": "specialist_review_needed"}},
        ]
        drafts = [generate_care_plan_options(profile, []) for profile in profiles]
        self.assertEqual(len({d["options"][0]["plan"]["nutrition_guidance"] for d in drafts}), 3)
        self.assertIn("Kidney assessment", drafts[2]["options"][0]["plan"]["nutrition_guidance"])
        self.assertNotEqual(drafts[0]["options"][0]["plan"]["activity_restrictions"], drafts[2]["options"][0]["plan"]["activity_restrictions"])
        self.assertEqual(self.provider_mock.call_args_list[-1].args[0]["clinical_context"]["patient_age"], 75)

    def test_dietary_preferences_and_recorded_allergens_are_enforced(self):
        for pattern, allergies, text in (
            ("vegan", [], "Discuss adding paneer and vegetables to the meal plan with the care team."),
            ("vegetarian", [], "Discuss fish as a protein source with vegetables and grains for meals."),
            ("mixed", ["peanut"], "Discuss peanuts as a protein source alongside vegetables in meals."),
        ):
            def invalid(payload):
                result = provider_fixture(payload)
                for option in result["options"]:
                    option["plan"]["nutrition_guidance"] = text
                return result
            with self.subTest(pattern=pattern), patch("care_rag._provider_generate", side_effect=invalid):
                with self.assertRaises(PatientDraftUnavailable):
                    generate_care_plan_options({**self.case, "care_context": {
                        "dietary_pattern": pattern, "food_allergies": allergies}}, [])

    def test_invalid_alternative_is_discarded_only_if_two_valid_options_remain(self):
        def one_bad_option(payload):
            result = provider_fixture(payload)
            result["options"][0]["plan"]["activity_clearance"] = "approved"
            return result
        with patch("care_rag._provider_generate", side_effect=one_bad_option):
            draft = generate_care_plan_options(self.case, [])
        self.assertEqual(len(draft["options"]), 2)
        self.assertNotIn("assessment", [option["id"] for option in draft["options"]])
        self.assertTrue(all(option["plan"]["activity_clearance"] == "none" for option in draft["options"]))

    def test_context_validation_and_saved_context_fingerprint(self):
        for invalid in ({"recent_vitals": {"hba1c_percent": True}}, {"dietary_pattern": "invented"}, {"food_allergies": "nuts"}):
            with self.assertRaises(ValueError):
                validate_care_context(invalid)
        context = {"dietary_pattern": "vegan", "food_allergies": ["peanut"], "current_medications": ["metformin"], "recent_vitals": {"hba1c_percent": 8.2}}
        response = self.client.post(self.url, headers=self.doctor, json={"doctor_grade": 3, "doctor_note": "Reviewed retinal findings", "care_context": context})
        self.assertEqual(response.status_code, 200, response.json)
        draft = response.json
        self.assertEqual(self.approve(draft, care_context={**context, "dietary_pattern": "mixed"}).status_code, 400)
        saved = self.approve(draft, care_context=context)
        self.assertEqual(saved.status_code, 200, saved.json)
        self.assertEqual(self.db.cases.find_one({"id": "c1"})["care_context"], context)

    def test_review_and_draft_distinguish_blank_and_invalid_measurements(self):
        review_url = "/api/doc/cases/c1/review"
        data = {"doctor_grade": 3, "doctor_note": "Reviewed retinal findings"}
        for field, value, label in (
            ("hba1c_percent", 0, "Lab HbA1c (%)"),
            ("glucose_mg_dl", -5, "Blood sugar (mg/dL)"),
            ("glucose_mg_dl", 1501, "Blood sugar (mg/dL)"),
            ("bp_systolic", 301, "Blood pressure: upper number"),
            ("bp_diastolic", -20, "Blood pressure: lower number"),
        ):
            invalid = {**data, "care_context": {"recent_vitals": {field: value}}}
            for path in (self.url, review_url):
                payload = invalid if path == self.url else {**invalid, "action": "review"}
                with self.subTest(path=path, field=field, value=value):
                    response = self.client.post(path, json=payload, headers=self.doctor)
                    self.assertEqual(response.status_code, 400, response.json)
                    self.assertIn(label, response.json["error"])

        blank = {"recent_vitals": {"hba1c_percent": None, "glucose_mg_dl": ""}}
        draft = self.client.post(self.url, json={**data, "care_context": blank}, headers=self.doctor)
        self.assertEqual(draft.status_code, 200, draft.json)
        with patch("app.notify_review_completed"):
            saved = self.client.post(review_url, json={**data, "action": "review", "care_context": blank},
                                     headers=self.doctor)
        self.assertEqual(saved.status_code, 200, saved.json)
        self.assertEqual(self.db.cases.find_one({"id": "c1"})["care_context"], {"recent_vitals": {}})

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
        public = patient_cases[0]["care_plan"]
        self.assertNotIn("suggestion", public)
        self.assertNotIn(draft["draft_id"], str(public))
        self.assertNotIn("exercise_assessment", public)
        self.assertEqual(public["draft_sources"]["mode"], "gemini_patient_specific")
        nutrition = public["draft_sources"]["fields"]["nutrition_guidance"]
        self.assertTrue(nutrition["edited"])
        self.assertTrue(nutrition["references"])
        self.assertNotIn("excerpt", nutrition["references"][0])
        ids = saved["suggestion"]["field_citations"]["nutrition_guidance"]
        self.assertEqual({ref["title"] for ref in nutrition["references"]},
                         {s["title"] for s in saved["suggestion"]["sources"] if s["id"] in ids})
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
