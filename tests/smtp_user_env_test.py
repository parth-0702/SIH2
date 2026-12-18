"""SMTP_USER / SMTP_USERNAME fallback: login uses either env name."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))


class SmtpUserEnvTest(unittest.TestCase):
    def setUp(self):
        self._saved = {
            key: os.environ.get(key)
            for key in (
                "SMTP_HOST", "SMTP_PORT", "SMTP_FROM", "SMTP_USER",
                "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_USE_TLS",
                "NOTIFICATIONS_ENABLED", "PATIENT_APP_LINK", "SENDGRID_API_KEY",
            )
        }
        os.environ["SENDGRID_API_KEY"] = ""
        os.environ["SMTP_HOST"] = "smtp.test.local"
        os.environ["SMTP_PORT"] = "587"
        os.environ["SMTP_FROM"] = "noreply@test.local"
        os.environ["SMTP_PASSWORD"] = "secret-not-logged"
        os.environ["SMTP_USE_TLS"] = "true"
        os.environ["NOTIFICATIONS_ENABLED"] = "true"
        os.environ["PATIENT_APP_LINK"] = "netrascreen://patient"
        os.environ.pop("SMTP_USERNAME", None)
        os.environ["SMTP_USER"] = "only-user-env@test.local"

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_notifications_login_with_smtp_user_only(self):
        from notifications import _send_smtp
        from email.message import EmailMessage

        msg = EmailMessage()
        msg["From"] = "noreply@test.local"
        msg["To"] = "patient@example.com"
        msg["Subject"] = "test"
        msg.set_content("body")

        smtp = MagicMock()
        with patch("notifications.smtplib.SMTP", return_value=smtp) as ctor:
            smtp.__enter__ = MagicMock(return_value=smtp)
            smtp.__exit__ = MagicMock(return_value=False)
            _send_smtp(msg)
        ctor.assert_called_once()
        smtp.login.assert_called_once_with("only-user-env@test.local", "secret-not-logged")

    def test_patient_api_login_with_smtp_user_only(self):
        from patient_api import _send_mail

        smtp = MagicMock()
        with patch("patient_api.smtplib.SMTP", return_value=smtp) as ctor:
            smtp.__enter__ = MagicMock(return_value=smtp)
            smtp.__exit__ = MagicMock(return_value=False)
            status = _send_mail("patient@example.com", "raw-token", "activation")
        self.assertEqual(status, "sent")
        ctor.assert_called_once()
        smtp.login.assert_called_once_with("only-user-env@test.local", "secret-not-logged")


if __name__ == "__main__":
    unittest.main()
