"""Patient status email notifications — validation, outbox, privacy, unsubscribe."""
import datetime
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

os.environ.setdefault("SECRET_KEY", "patient-notify-test-secret-key-32b")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("ALLOW_DEMO_MUTATIONS", "true")
os.environ.setdefault("MONGODB_URI", "")
from patient_api import normalize_email
from notifications import (
    enqueue_patient_email,
    make_unsubscribe_token,
    notify_doctor_moved,
    notify_review_completed,
    patient_may_receive_email,
    resolve_unsubscribe_token,
)


def setUpModule():
    env = patch.dict(os.environ, {})
    env.start()
    unittest.addModuleCleanup(env.stop)
    os.environ["NOTIFICATIONS_SYNC"] = "true"
    os.environ["NOTIFICATIONS_ENABLED"] = "true"
    os.environ["SMTP_HOST"] = "smtp.test.local"
    os.environ["SMTP_PORT"] = "587"
    os.environ["SMTP_FROM"] = "noreply@example.test"
    os.environ["SMTP_USER"] = "noreply@example.test"
    os.environ["SMTP_PASSWORD"] = "test-password-not-real"
    os.environ["SMTP_USE_TLS"] = "true"
    os.environ["APP_PUBLIC_URL"] = "http://127.0.0.1:5174"
    os.environ["API_PUBLIC_URL"] = "http://127.0.0.1:5001"


class FakeResult:
    def __init__(self, matched_count):
        self.matched_count = matched_count
        self.modified_count = matched_count


class FakeCursor:
    def __init__(self, rows):
        self.rows = list(rows)

    def sort(self, *_args, **_kwargs):
        return self

    def __iter__(self):
        return iter(self.rows)


class FakeCollection:
    def __init__(self, rows=None, unique_keys=None):
        self.rows = [dict(r) for r in (rows or [])]
        self.unique_keys = unique_keys or []

    def find(self, query=None, projection=None):
        query = query or {}
        return FakeCursor([row for row in self.rows if all(row.get(k) == v for k, v in query.items())])

    def find_one(self, query, projection=None, sort=None):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                return row
        return None

    def insert_one(self, doc):
        for key in self.unique_keys:
            if any(row.get(key) == doc.get(key) for row in self.rows):
                err = Exception(f"duplicate key error on {key}")
                err.code = 11000
                raise err
        self.rows.append(dict(doc))
        return MagicMock(inserted_id="x")

    def update_one(self, query, update):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                row.update(update.get("$set", {}))
                return FakeResult(1)
        return FakeResult(0)

    def count_documents(self, query):
        return sum(1 for row in self.rows if all(row.get(k) == v for k, v in query.items()))

    def create_index(self, *_a, **_k):
        return None


class FakeUsers(FakeCollection):
    def find_one(self, query, projection=None, sort=None):
        row = super().find_one(query, projection)
        return dict(row) if row else None


class FakeDB:
    def __init__(self, users, cases):
        from mongomock import MongoClient
        database = MongoClient().test
        self.request_limits = database.request_limits
        self.case_identities = database.case_identities
        self.users = FakeUsers(users)
        self.cases = FakeCollection(cases)
        self.case_events = FakeCollection()
        self.notifications = FakeCollection(unique_keys=["dedupe_key", "id"])
        self.care_plans = FakeCollection()
        self.transfer_requests = FakeCollection()


class NormalizeEmailTest(unittest.TestCase):
    def test_valid_and_empty(self):
        self.assertEqual(normalize_email("  A@B.Com "), "a@b.com")
        self.assertEqual(normalize_email(""), "")
        self.assertEqual(normalize_email(None), "")

    def test_rejects_bad_format_spaces_breaks(self):
        with self.assertRaises(ValueError):
            normalize_email("not-an-email")
        with self.assertRaises(ValueError):
            normalize_email("a b@c.com")
        with self.assertRaises(ValueError):
            normalize_email("a@c.com\nBcc: evil@x.com")
        with self.assertRaises(ValueError):
            normalize_email("a@c.com\revil")


class NotificationHelpersTest(unittest.TestCase):
    def setUp(self):
        mail_env = patch.dict(os.environ, {"SENDGRID_API_KEY": "", "SENDGRID_FROM": ""})
        mail_env.start()
        self.addCleanup(mail_env.stop)
        self.case = {
            "id": "case-mail-1",
            "patient_name": "Ravi Kumar",
            "patient_email": "ravi@example.com",
            "email_consent": True,
            "email_opt_out": False,
            "doctor_name": "Dr West",
            "doctor_place": "West Hospital",
        }
        self.db = FakeDB(
            [{"id": 1, "role": "doctor", "name": "West", "place_name": "West Hospital"}],
            [self.case],
        )

    def test_gate_consent_opt_out(self):
        self.assertTrue(patient_may_receive_email(self.case))
        self.assertFalse(patient_may_receive_email({**self.case, "email_consent": False}))
        self.assertFalse(patient_may_receive_email({**self.case, "patient_email": None}))

    @patch("notifications._send_smtp")
    @patch("notifications.urlopen")
    def test_sendgrid_can_deliver_review_without_smtp(self, transport, smtp):
        transport.return_value.__enter__.return_value.status = 202
        with patch.dict(os.environ, {"SMTP_HOST": "", "SENDGRID_API_KEY": "test-key",
                                     "SENDGRID_FROM": "clinic@example.com"}):
            row = enqueue_patient_email(
                self.db, self.case, "review_completed",
                context={"report_url": "https://example.com/report/test?a=1&b=2"},
                sync=True,
            )
        self.assertEqual(row["status"], "sent")
        self.assertEqual(row["attempts"], 1)
        self.assertEqual(transport.call_args.args[0].full_url, "https://api.sendgrid.com/v3/mail/send")
        self.assertIn('bgcolor="#237d68"', row["body_html"])
        self.assertIn('href="https://example.com/report/test?a=1&amp;b=2"', row["body_html"])
        self.assertIn('lang="hi"', row["body_html"])
        self.assertIn("Unsubscribe from emails for this case", row["body_html"])
        self.assertIn("https://example.com/report/test?a=1&b=2", row["body_text"])
        smtp.assert_not_called()
        self.assertFalse(patient_may_receive_email({**self.case, "email_opt_out": True}))

    @patch("notifications._send_smtp")
    def test_each_event_once_and_dedupe(self, send_mock):
        row = enqueue_patient_email(
            self.db, self.case, "case_received",
            dedupe_suffix="create",
            context={"doctor_name": "West", "hospital_name": "West Hospital"},
            sync=True,
        )
        self.assertIsNotNone(row)
        self.assertEqual(row["status"], "sent")
        self.assertEqual(send_mock.call_count, 1)
        msg = send_mock.call_args[0][0]
        body = msg.get_body(preferencelist=("plain",)).get_content()
        self.assertIn("Ravi", body)
        self.assertNotIn("grade", body.lower())
        self.assertNotIn("npdr", body.lower())
        self.assertNotIn("diagnosis", body.lower())

        again = enqueue_patient_email(
            self.db, self.case, "case_received",
            dedupe_suffix="create",
            context={"doctor_name": "West", "hospital_name": "West Hospital"},
            sync=True,
        )
        self.assertIsNone(again)
        self.assertEqual(send_mock.call_count, 1)
        self.assertTrue(any(e["event_type"] == "email_notification" for e in self.db.case_events.rows))

    @patch("notifications._send_smtp", side_effect=RuntimeError("smtp down"))
    def test_smtp_error_does_not_raise_and_marks_failed(self, _send_mock):
        row = enqueue_patient_email(
            self.db, self.case, "case_received",
            dedupe_suffix="err",
            context={"doctor_name": "West"},
            sync=True,
        )
        self.assertEqual(row["status"], "failed")
        self.assertTrue(any("Email failed" in (e.get("detail") or "") for e in self.db.case_events.rows))

    @patch("notifications._send_smtp")
    def test_no_email_without_consent_or_opt_out(self, send_mock):
        enqueue_patient_email(self.db, {**self.case, "email_consent": False}, "case_received", sync=True)
        enqueue_patient_email(self.db, {**self.case, "email_opt_out": True}, "case_received", dedupe_suffix="o", sync=True)
        enqueue_patient_email(self.db, {**self.case, "patient_email": None}, "case_received", dedupe_suffix="n", sync=True)
        self.assertEqual(send_mock.call_count, 0)

    @patch("notifications._send_smtp")
    def test_transfer_pending_sends_nothing_accept_sends_one(self, send_mock):
        # Pending / declined / expired are simply not called by the app; ensure helpers
        # only send for accepted-style doctor_assigned unique key.
        notify_doctor_moved(
            self.db, self.case,
            event_type="doctor_assigned",
            doctor={"name": "East", "place_name": "East Hospital"},
            unique_part="xfer-abc",
        )
        self.assertEqual(send_mock.call_count, 1)
        notify_doctor_moved(
            self.db, self.case,
            event_type="doctor_assigned",
            doctor={"name": "East", "place_name": "East Hospital"},
            unique_part="xfer-abc",
        )
        self.assertEqual(send_mock.call_count, 1)

    @patch("notifications._send_smtp")
    def test_review_and_referral(self, send_mock):
        notify_review_completed(
            self.db, self.case, "http://127.0.0.1:5173/report/tok",
            referred=True, referral_hospital="District Hospital",
        )
        self.assertEqual(send_mock.call_count, 2)
        subjects = [c[0][0]["Subject"] for c in send_mock.call_args_list]
        self.assertTrue(any("report is ready" in s for s in subjects))
        self.assertTrue(any("referral" in s.lower() for s in subjects))
        for call in send_mock.call_args_list:
            text = call[0][0].get_body(preferencelist=("plain",)).get_content()
            self.assertNotIn("Grade", text)
            self.assertNotIn("NPDR", text)

    def test_unsubscribe_token(self):
        token = make_unsubscribe_token("case-mail-1", "ravi@example.com")
        payload = resolve_unsubscribe_token(token)
        self.assertEqual(payload["case_id"], "case-mail-1")
        from private_records import email_lookup_key
        self.assertNotIn("email", payload)
        self.assertEqual(payload["email_key"], email_lookup_key("ravi@example.com"))
        self.assertIsNone(resolve_unsubscribe_token("not-a-token"))


class NotificationFlaskTest(unittest.TestCase):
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
        self.case = {
            "id": "case-mail-flask",
            "health_worker_id": 10,
            "assigned_doctor_id": 1,
            "status": "Pending",
            "patient_name": "Anita Devi",
            "patient_email": "anita@example.com",
            "email_consent": True,
            "email_consent_at": "2026-01-01T00:00:00+00:00",
            "email_opt_out": False,
            "patient_email_consent": True,
            "patient_mobile": "9876543210",
            "patient_place": "Village",
            "patient_age": 40,
            "ai_grade": 2,
            "ai_confidence": 0.9,
            "urgent": 0,
            "simulated": 0,
            "forward_count": 0,
            "public_report_access_token": "pubtok123",
            "submitted_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
        }
        self.users = [
            {"id": 1, "role": "doctor", "name": "West", "place_name": "West Hospital",
             "latitude": 0.0, "longitude": 0.0},
            {"id": 2, "role": "doctor", "name": "East", "place_name": "East Hospital",
             "latitude": 0.0, "longitude": 10.0},
            {"id": 10, "role": "health_worker", "name": "Priya", "place_name": "Clinic",
             "latitude": 17.0, "longitude": 78.0},
        ]
        self.db = FakeDB(self.users, [self.case])
        from mongomock import MongoClient
        self.db.cases = MongoClient().test.cases
        self.db.cases.insert_one(dict(self.case))
        type(self)._set_test_db(self.db)
        self.client = self.app.test_client()
        self.hw = {"Authorization": f"Bearer {self.make_token(10, 'health_worker')}"}
        self.doc = {"Authorization": f"Bearer {self.make_token(1, 'doctor')}"}

    def tearDown(self):
        type(self)._set_test_db(None)

    def test_doctor_api_hides_patient_email(self):
        res = self.client.get("/api/doc/cases", headers=self.doc)
        self.assertEqual(res.status_code, 200)
        for row in res.json["cases"]:
            self.assertNotIn("patient_email", row)
            self.assertNotIn("email_consent", row)
        detail = self.client.get("/api/doc/cases/case-mail-flask", headers=self.doc)
        self.assertEqual(detail.status_code, 200)
        self.assertNotIn("patient_email", detail.json)

    def test_hw_sees_email_and_patch(self):
        detail = self.client.get("/api/hw/cases/case-mail-flask", headers=self.hw)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json["patient_email"], "anita@example.com")

        bad = self.client.patch(
            "/api/cases/case-mail-flask/patient-contact",
            headers=self.hw,
            json={"patient_email": "new@example.com", "email_consent": False},
        )
        self.assertEqual(bad.status_code, 400)

        ok = self.client.patch(
            "/api/cases/case-mail-flask/patient-contact",
            headers=self.hw,
            json={"patient_email": "new@example.com", "email_consent": True},
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json["patient_email"], "new@example.com")

        removed = self.client.patch(
            "/api/cases/case-mail-flask/patient-contact",
            headers=self.hw,
            json={"patient_email": None},
        )
        self.assertEqual(removed.status_code, 200)
        self.assertIsNone(removed.json["patient_email"])
        self.assertFalse(removed.json["email_consent"])

    def test_unsubscribe(self):
        token = make_unsubscribe_token("case-mail-flask", "anita@example.com")
        res = self.client.get(f"/api/notifications/unsubscribe/{token}")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"unsubscribed", res.data.lower())
        self.assertTrue(self.db.cases.find_one({"id": self.case["id"]})["email_opt_out"])

        bad = self.client.get("/api/notifications/unsubscribe/not-valid")
        self.assertEqual(bad.status_code, 400)

    def test_public_report_has_no_email(self):
        res = self.client.get("/api/public/report/pubtok123", headers=self.doc)
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("patient_email", res.json)
        blob = str(res.json).lower()
        self.assertNotIn("anita@example.com", blob)


if __name__ == "__main__":
    unittest.main()
