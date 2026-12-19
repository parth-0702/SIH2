"""Isolated patient handoff contracts; no Atlas or SMTP credentials required."""
import os
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".test_deps"))
sys.path.insert(0, str(ROOT / "services" / "backend"))
os.environ["ENVIRONMENT"] = "development"
os.environ["SECRET_KEY"] = "test-only-secret-key-32-bytes-long"
os.environ["MONGODB_URI"] = ""

import mongomock
import bcrypt
from app import app
from auth import make_token
from db import init_db, set_test_db
from patient_api import _consume, _token, _send_mail


class PatientHandoffTest(unittest.TestCase):
    def test_invitation_has_html_and_plain_text_without_sending_mail(self):
        with patch.dict(os.environ, {"SMTP_HOST": "smtp.example.test", "SMTP_FROM": "clinic@example.test",
                                     "SMTP_USER": "clinic-user", "SMTP_USERNAME": "", "SMTP_PASSWORD": "test-only",
                                     "PATIENT_ONBOARDING_URL": "https://example.test/patient/start",
                                     "SENDGRID_API_KEY": ""}), patch("patient_api.smtplib.SMTP") as transport:
            self.assertEqual(_send_mail("patient@example.test", "demo-token-not-valid", "activation"), "sent")
            smtp = transport.return_value.__enter__.return_value
            self.assertTrue(smtp.starttls.call_args.kwargs["context"].check_hostname)
            smtp.login.assert_called_once_with("clinic-user", "test-only")
            message = smtp.send_message.call_args.args[0]
            self.assertEqual(message.get_content_type(), "multipart/alternative")
            self.assertIn("Choose a password", message.get_body(preferencelist=("plain",)).get_content())
            self.assertIn("Activate my account", message.get_body(preferencelist=("html",)).get_content())

    def test_review_sends_https_invitation_that_activates_from_another_network(self):
        with patch.dict(os.environ, {
            "SENDGRID_API_KEY": "test-key", "SENDGRID_FROM": "clinic@example.test",
            "PATIENT_ONBOARDING_URL": "https://example.test/patient/start",
        }), patch("patient_api.urlopen") as transport:
            transport.return_value.__enter__.return_value.status = 202
            response = self.review()
            self.assertEqual(response.json["invitation_status"], "sent")
            transport.assert_called_once()
            mail = transport.call_args.args[0]
            self.assertEqual(mail.full_url, "https://api.sendgrid.com/v3/mail/send")
            self.assertEqual(mail.get_header("Authorization"), "Bearer test-key")
            payload = json.loads(mail.data)
            self.assertEqual(payload["personalizations"], [{"to": [{"email": "a@example.com"}]}])
            self.assertFalse(payload["tracking_settings"]["click_tracking"]["enable"])
            self.assertEqual([part["type"] for part in payload["content"]], ["text/plain", "text/html"])
            line = next(line for line in payload["content"][0]["value"].splitlines()
                        if line.startswith("Activate my account: "))
            token = parse_qs(urlsplit(line.removeprefix("Activate my account: ")).fragment)["token"][0]

        phone = {"REMOTE_ADDR": "198.51.100.25"}
        password = "sample-account-password"
        activated = self.client.post("/api/v1/patient/activate",
                                     json={"token": token, "password": password}, environ_overrides=phone)
        self.assertEqual(activated.status_code, 200, activated.json)
        self.assertEqual(self.db.cases.find_one({"id": "case-a"})["invitation_status"], "activated")
        login = self.client.post("/api/v1/patient/login",
                                 json={"email": "a@example.com", "password": password}, environ_overrides=phone)
        self.assertEqual(login.status_code, 200, login.json)
        headers = {"Authorization": f"Bearer {login.json['token']}"}
        cases = self.client.get("/api/v1/patient/cases", headers=headers, environ_overrides=phone)
        self.assertEqual([case["id"] for case in cases.json["cases"]], ["case-a"])

    def test_rejected_https_invitation_preserves_review(self):
        with patch.dict(os.environ, {"SENDGRID_API_KEY": "rejected", "SENDGRID_FROM": "clinic@example.test"}), \
                patch("patient_api.urlopen", side_effect=HTTPError("https://api.sendgrid.com/v3/mail/send",
                                                                  401, "Unauthorized", {}, None)):
            response = self.review()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "Reviewed")
        self.assertEqual(response.json["invitation_status"], "failed")

    def test_doctor_can_replace_expired_invitation(self):
        route = "/api/v1/doctor/cases/case-a/retry-invitation"
        with patch("patient_api._send_mail", return_value="sent") as mail:
            self.assertEqual(self.review().json["invitation_status"], "sent")
            self.assertEqual(self.client.get(route).status_code, 401)
            check = self.client.get(route, headers=self.doc_headers)
            self.assertFalse(check.json["can_retry"])
            self.assertTrue(check.json["expires_at"])
            self.assertEqual(self.client.post(route, headers=self.doc_headers).status_code, 409)
            self.db.patient_tokens.delete_many({"kind": "activation"})
            self.assertTrue(self.client.get(route, headers=self.doc_headers).json["can_retry"])
            self.assertEqual(mail.call_count, 1)
            self.assertEqual(self.client.post(route, headers=self.doc_headers).json["delivery_status"], "sent")
            self.assertNotEqual(mail.call_args_list[0].args[1], mail.call_args_list[1].args[1])

    def test_onboarding_configuration_is_public_and_contains_no_patient_data(self):
        with patch.dict(os.environ, {"PATIENT_APP_DOWNLOAD_URL": "https://example.test/app.apk"}):
            response = self.client.get("/api/v1/patient/onboarding")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json, {"download_url": "https://example.test/app.apk"})
            self.assertEqual(response.headers["Cache-Control"], "no-store")

    def setUp(self):
        self.db = mongomock.MongoClient().netra_test
        set_test_db(self.db)
        init_db(self.db)
        self.db.users.insert_one({"id": 1, "username": "doctor", "name": "Dr Test", "place_name": "Clinic",
                                  "role": "doctor", "password": ""})
        self.db.users.insert_one({"id": 2, "username": "worker", "name": "Worker", "place_name": "Clinic",
                                  "role": "health_worker", "password": ""})
        self.db.cases.insert_one({"id": "case-a", "patient_name": "Patient A", "patient_email": "a@example.com",
                                  "patient_email_consent": True, "assigned_doctor_id": 1, "health_worker_id": 2,
                                  "status": "Pending", "ai_grade": 2, "doctor_grade": None,
                                  "submitted_at": "2026-01-01T00:00:00+00:00"})
        self.client = app.test_client()
        self.doc_headers = {"Authorization": f"Bearer {make_token(1, 'doctor')}"}

    def tearDown(self):
        set_test_db(None)

    @patch("private_records.IS_PRODUCTION", True)
    @patch.dict(os.environ, {"PATIENT_DATA_KEY": ""})
    def test_legacy_sign_in_with_unavailable_encryption_key(self):
        self.db.users.insert_one({
            "id": 3, "role": "patient", "username": "patient:legacy", "name": "Test",
            "patient_id": "legacy", "patient_email": "legacy@example.test", "activated_at": "2026-01-01",
            "password": bcrypt.hashpw(b"test-password", bcrypt.gensalt(rounds=4)).decode(),
        })
        path = "/api/v1/patient/login"
        body = {"email": " Legacy@Example.test ", "password": "test-password"}
        response = self.client.post(path, json=body)
        self.assertEqual(response.status_code, 200)
        headers = {"Authorization": "Bearer " + response.json["token"]}
        self.assertEqual(self.client.get("/api/v1/patient/me", headers=headers).json["patient_id"], "legacy")
        self.assertEqual(self.client.get("/api/v1/patient/cases", headers=headers).status_code, 200)
        self.assertNotIn("@", self.db.auth_attempts.find_one()["key"])
        self.assertEqual(self.client.post(path, json={**body, "password": "wrong"}).status_code, 401)
        self.assertEqual(self.client.post(path, json={**body, "email": "unknown@example.test"}).status_code, 401)
        self.db.users.update_one({"id": 3}, {"$set": {"activated_at": None}})
        self.assertEqual(self.client.post(path, json=body).status_code, 401)
        self.db.users.update_one({"id": 3}, {"$set": {"activated_at": "2026-01-01", "patient_email_key": "index"}})
        self.assertEqual(self.client.post(path, json=body).status_code, 503)
        self.assertEqual(self.client.get("/readyz").status_code, 503)

    def test_eye_health_walkthrough_follows_review_and_replacement(self):
        from mongomock.gridfs import enable_gridfs_integration
        enable_gridfs_integration()
        self.db.users.insert_one({"id": 3, "role": "patient", "username": "patient",
                                  "patient_id": "pat-a", "activated_at": "2026-01-01"})
        headers = {"Authorization": f"Bearer {make_token(3, 'patient')}"}
        self.db.cases.update_one({"id": "case-a"}, {"$set": {"patient_id": "pat-a"}})
        path = "/api/doc/cases/case-a/walkthrough"
        cases = "/api/v1/patient/cases"

        def record(content):
            response = self.client.post(path, headers=self.doc_headers, data={
                "audio": (io.BytesIO(content), "voice.wav", "audio/wav"),
                "timeline": json.dumps({"duration_ms": 2000, "events": []}),
            })
            self.assertEqual(response.status_code, 201)
            return response.json["id"]

        first = record(b"first")
        self.assertEqual(self.client.get(cases, headers=headers).json["cases"], [])
        self.db.cases.update_one({"id": "case-a"}, {"$set": {"status": "Reviewed", "doctor_grade": 1}})
        self.assertTrue(self.client.get(cases, headers=headers).json["cases"][0]["has_walkthrough"])
        second = record(b"second")
        media = cases + "/case-a/walkthrough/media?kind=audio&version="
        self.assertEqual(self.client.get(media + first, headers=headers).status_code, 404)
        self.assertEqual(self.client.get(media + second, headers=headers).data, b"second")
        self.client.delete(path, headers=self.doc_headers)
        self.assertFalse(self.client.get(cases, headers=headers).json["cases"][0]["has_walkthrough"])

    def test_patient_login_rejects_non_object_and_disables_caching(self):
        response = self.client.post("/api/v1/patient/login", json=["invalid"])
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.cache_control.no_store)

    def test_legacy_android_json_header_allows_bodyless_patient_reads(self):
        self.db.users.insert_one({"id": 3, "username": "patient-test", "role": "patient",
                                  "patient_id": "patient-test", "activated_at": "2026-01-01"})
        headers = {"Authorization": f"Bearer {make_token(3, 'patient')}"}
        for path in ("cases", "summary"):
            with self.subTest(path=path):
                response = self.client.get(f"/api/v1/patient/{path}", headers=headers,
                                           content_type="application/json")
                self.assertEqual(response.status_code, 200, response.json)
        invalid = self.client.get("/api/v1/patient/cases", headers=headers,
                                  content_type="application/json", data="[]")
        self.assertEqual(invalid.status_code, 400)

    def test_changed_role_requires_new_session(self):
        self.db.users.update_one({"id": 1}, {"$set": {"role": "patient"}})
        self.assertEqual(self.client.get("/api/v1/patient/me", headers=self.doc_headers).status_code, 401)

    def review(self, **overrides):
        body = {"action": "review", "doctor_grade": 3, "doctor_note": "Reviewed independently",
                "care_plan": {"follow_up_interval": "In 2 weeks", "activity_clearance": "none"}}
        body.update(overrides)
        return self.client.post("/api/doc/cases/case-a/review", json=body, headers=self.doc_headers)

    def test_no_patient_or_invitation_before_review_and_no_consent(self):
        self.assertEqual(self.db.users.count_documents({"role": "patient"}), 0)
        self.assertEqual(self.db.patient_invitations.count_documents({}), 0)
        self.db.cases.update_one({"id": "case-a"}, {"$set": {"patient_email_consent": False}})
        response = self.review()
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["invitation_status"], "no_email_consent")
        self.assertEqual(self.db.users.count_documents({"role": "patient"}), 0)
        self.assertEqual(self.db.care_plans.count_documents({"case_id": "case-a"}), 1)

    def test_suggestions_require_selection_and_doctor_approval(self):
        self.db.cases.update_one({"id": "case-a"}, {"$set": {"patient_email_consent": False, "patient_age": 45}})
        offered = self.client.get("/api/doc/cases/case-a/care-plan-options", headers=self.doc_headers)
        self.assertEqual(offered.status_code, 200)
        self.assertEqual(self.client.get("/api/doc/cases/case-a/care-plan-options").status_code, 401)
        self.assertEqual(self.client.get("/api/doc/cases/case-a/care-plan-options", headers={
            "Authorization": f"Bearer {make_token(2, 'health_worker')}"}).status_code, 403)
        self.assertEqual(len(offered.json["options"]), 3)
        for option in offered.json["options"]:
            self.assertEqual(option["safety_status"], "insufficient information")
            self.assertEqual(option["plan"]["activity_clearance"], "none")
            self.assertNotIn("step_goal", option["plan"])
            self.assertEqual(option["available_context"]["patient_age"], 45)
            self.assertNotIn("patient_age", option["missing_information"])
            self.assertTrue(option["sources"])
        self.assertEqual(self.db.care_plans.count_documents({}), 0)
        chosen = offered.json["options"][1]
        edited = {**chosen["plan"], "nutrition_guidance": "Reviewed and individualized by Dr Test."}
        denied = self.review(care_plan=edited, suggestion_option_id=chosen["id"])
        self.assertEqual(denied.status_code, 400)
        self.assertEqual(self.db.care_plans.count_documents({}), 0)
        saved = self.review(care_plan=edited, suggestion_option_id=chosen["id"], approve_care_plan=True)
        self.assertEqual(saved.status_code, 200, saved.json)
        plan = self.db.care_plans.find_one({"case_id": "case-a"})
        self.assertEqual(plan["author_id"], 1)
        self.assertTrue(plan["approved_at"])
        self.assertEqual(plan["suggestion"]["option_id"], chosen["id"])
        self.assertEqual(plan["suggestion"]["edits"]["nutrition_guidance"]["approved"], edited["nutrition_guidance"])
        self.assertEqual(plan["plan"]["nutrition_guidance"], edited["nutrition_guidance"])

    def test_selected_draft_reaches_patient_only_after_approval(self):
        offered = self.client.get("/api/doc/cases/case-a/care-plan-options", headers=self.doc_headers)
        chosen = offered.json["options"][0]
        edited = {**chosen["plan"], "follow_up_interval": "In 3 weeks after clinician review"}
        self.assertEqual(self.db.users.count_documents({"role": "patient"}), 0)
        self.assertEqual(self.db.care_plans.count_documents({}), 0)
        with patch("patient_api._send_mail", return_value="sent"):
            approved = self.review(care_plan=edited, suggestion_option_id=chosen["id"], approve_care_plan=True)
        self.assertEqual(approved.status_code, 200, approved.json)
        patient = self.db.users.find_one({"role": "patient"})
        self.assertIsNotNone(patient)
        headers = {"Authorization": f"Bearer {make_token(patient['id'], 'patient')}"}
        displayed = self.client.get("/api/v1/patient/cases", headers=headers)
        self.assertEqual(displayed.status_code, 200, displayed.json)
        visible = displayed.json["cases"][0]["care_plan"]
        self.assertEqual(visible["plan"]["follow_up_interval"], edited["follow_up_interval"])
        self.assertEqual(visible["author_id"], 1)
        self.assertTrue(visible["approved_at"])

    def test_intake_rejects_email_consent_without_address(self):
        response = self.client.post("/api/hw/submit", headers={"Authorization": f"Bearer {make_token(2, 'health_worker')}"},
            data={"photo": (io.BytesIO(b"not-an-image"), "photo.png"), "patient_email_consent": "true"},
            content_type="multipart/form-data")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Email is required", response.json["error"])

    def test_review_invite_activation_and_ownership(self):
        sent = []
        with patch("patient_api._send_mail", side_effect=lambda email, token, kind: sent.append(token) or "sent"):
            response = self.review()
            self.assertEqual(response.status_code, 200, response.json)
            self.assertEqual(response.json["doctor_grade"], 3)
            self.assertEqual(response.json["ai_grade"], 2)
            self.assertEqual(response.json["invitation_status"], "sent")
            self.assertEqual(self.db.users.count_documents({"role": "patient"}), 1)
            self.review()
            self.assertEqual(len(sent), 1)
            self.assertEqual(self.db.care_plans.count_documents({"case_id": "case-a"}), 1)
        activation = self.client.post("/api/v1/patient/activate", json={"token": sent[0], "password": "long-test-password-123"})
        self.assertEqual(activation.status_code, 200, activation.json)
        self.assertEqual(self.client.post("/api/v1/patient/activate", json={"token": sent[0], "password": "long-test-password-123"}).status_code, 400)
        login = self.client.post("/api/v1/patient/login", json={"email": "a@example.com", "password": "long-test-password-123"})
        self.assertEqual(login.status_code, 200, login.json)
        headers = {"Authorization": f"Bearer {login.json['token']}"}
        own = self.client.get("/api/v1/patient/cases", headers=headers)
        self.assertEqual(len(own.json["cases"]), 1)
        self.assertEqual(own.json["cases"][0]["care_plan"]["plan"]["activity_clearance"], "none")
        self.assertEqual(self.client.get("/api/doc/cases/case-a", headers=headers).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/patient/cases/case-b/image", headers=headers).status_code, 404)
        exported = self.client.get("/api/v1/patient/export", headers=headers)
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(len(exported.json["cases"]), 1)
        self.assertNotIn("public_report_access_token", exported.json["cases"][0]["case"])
        deletion = self.client.post("/api/v1/patient/privacy-requests", json={"kind": "account_deletion"}, headers=headers)
        self.assertEqual(deletion.status_code, 201)
        self.assertEqual(deletion.json["status"], "requested")
        resets = []
        with patch("patient_api._send_mail", side_effect=lambda email, token, kind: resets.append(token) or "sent"):
            recovery = self.client.post("/api/v1/patient/recovery", json={"email": "a@example.com"})
            self.assertEqual(recovery.status_code, 200)
            self.assertEqual(len(resets), 1)
        sibling = _token(self.db, login.json["patient_id"], "reset")
        changed = self.client.post("/api/v1/patient/reset", json={"token": resets[0], "password": "another-long-password-456"})
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.client.post("/api/v1/patient/reset", json={
            "token": sibling, "password": "another-long-password-789"}).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/patient/cases", headers=headers).status_code, 401)
        fresh = self.client.post("/api/v1/patient/login", json={"email": "a@example.com", "password": "another-long-password-456"})
        self.assertEqual(self.client.get("/api/v1/patient/cases", headers={
            "Authorization": f"Bearer {fresh.json['token']}"}).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/patient/reset", json={"token": resets[0], "password": "another-long-password-456"}).status_code, 400)

    def test_entry_validation_and_idempotent_retry(self):
        with patch("patient_api._send_mail", return_value="delivery_not_configured"):
            self.review()
        user = self.db.users.find_one({"role": "patient"})
        self.db.users.update_one({"id": user["id"]}, {"$set": {"activated_at": "2026-01-01", "password": "unused"}})
        headers = {"Authorization": f"Bearer {make_token(user['id'], 'patient')}"}
        body = {"client_id": "one", "recorded_at": "2026-01-01T10:00:00+00:00", "value": 112,
                "unit": "mg/dL", "context": "fasting"}
        first = self.client.post("/api/v1/patient/entries/glucose", json=body, headers=headers)
        self.assertEqual(first.status_code, 201, first.json)
        second = self.client.post("/api/v1/patient/entries/glucose", json=body, headers=headers)
        self.assertEqual(second.json["id"], first.json["id"])
        self.assertEqual(self.db.patient_entries.count_documents({}), 1)
        self.assertEqual(self.client.post("/api/v1/patient/entries/hba1c", json=body, headers=headers).status_code, 400)
        meal = {"client_id": "meal-1", "recorded_at": "2026-01-01T12:00:00+00:00",
                "meal_type": "lunch", "items": ["1 roti", "1 bowl dal"]}
        self.assertEqual(self.client.post("/api/v1/patient/entries/meal", json=meal, headers=headers).status_code, 201)
        self.assertEqual(self.client.get("/api/v1/patient/entries/glucose", headers=self.doc_headers).status_code, 403)
        entry_url = f"/api/v1/patient/entries/glucose/{first.json['id']}"
        corrected = self.client.put(entry_url, json={**body, "value": 119}, headers=headers)
        self.assertEqual(corrected.status_code, 200, corrected.json)
        self.assertEqual(corrected.json["value"], 119)
        self.assertEqual(len(corrected.json["history"]), 1)
        self.assertEqual(self.client.delete(entry_url, headers=self.doc_headers).status_code, 403)
        self.assertEqual(self.client.delete(entry_url, headers=headers).status_code, 200)
        self.assertEqual(self.db.patient_entries.count_documents({"kind": "glucose"}), 0)

    def test_single_use_token(self):
        raw = _token(self.db, "patient-x", "activation")
        self.assertIsNotNone(_consume(self.db, raw, "activation"))
        self.assertIsNone(_consume(self.db, raw, "activation"))

    def test_failed_mail_preserves_review_and_authorized_retry(self):
        with patch("patient_api._send_mail", return_value="failed"):
            response = self.review()
        self.assertEqual(response.json["status"], "Reviewed")
        self.assertEqual(response.json["invitation_status"], "failed")
        self.assertEqual(self.db.users.count_documents({"role": "patient"}), 1)
        self.assertEqual(self.client.post("/api/v1/doctor/cases/case-a/retry-invitation").status_code, 401)
        with patch("patient_api._send_mail", return_value="sent"):
            retried = self.client.post("/api/v1/doctor/cases/case-a/retry-invitation", headers=self.doc_headers)
        self.assertEqual(retried.status_code, 200)
        self.assertEqual(retried.json["delivery_status"], "sent")
        self.assertEqual(self.db.users.count_documents({"role": "patient"}), 1)

    def test_exercise_requires_plan_and_health_connect_resync_replaces_daily_total(self):
        with patch("patient_api._send_mail", return_value="delivery_not_configured"):
            self.review()
        user = self.db.users.find_one({"role": "patient"})
        headers = {"Authorization": f"Bearer {make_token(user['id'], 'patient')}"}
        exercise = {"client_id": "exercise-1", "recorded_at": "2026-01-01T10:00:00+00:00",
                    "movement": "chair stand", "source": "on_device_pose", "repetitions": 5,
                    "duration_seconds": 60}
        self.assertEqual(self.client.post("/api/v1/patient/entries/exercise", json=exercise, headers=headers).status_code, 403)
        self.review(care_plan={"activity_clearance": "approved", "approved_activities": ["chair stand"]})
        self.assertEqual(self.client.post("/api/v1/patient/entries/exercise", json=exercise, headers=headers).status_code, 201)
        self.assertEqual(self.db.care_plans.count_documents({"case_id": "case-a"}), 2)
        steps = {"client_id": "health-connect:2026-01-01", "recorded_at": "2026-01-01T00:00:00+00:00",
                 "source": "health_connect", "sync_at": "2026-01-01T10:00:00+00:00", "count": 1000}
        self.assertEqual(self.client.post("/api/v1/patient/entries/steps", json=steps, headers=headers).status_code, 201)
        steps["count"] = 1500
        self.assertEqual(self.client.post("/api/v1/patient/entries/steps", json=steps, headers=headers).json["count"], 1500)
        self.assertEqual(self.db.patient_entries.count_documents({"kind": "steps"}), 1)


if __name__ == "__main__":
    unittest.main()
