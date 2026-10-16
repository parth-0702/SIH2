"""Invitation rendering contracts; no SMTP messages are sent."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "backend"))
from patient_mail import build_patient_mail, onboarding_settings


class PatientMailTest(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"PATIENT_ONBOARDING_URL": "https://example.test/patient/start", "PATIENT_APP_DOWNLOAD_URL": ""})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_activation_instructions_and_private_fragment(self):
        subject, plain, html = build_patient_mail("demo-token-not-valid", "activation")
        self.assertIn("activate", subject)
        self.assertIn("24 hours", plain)
        self.assertIn("at least 12 characters", plain)
        self.assertIn("Have an invitation? Activate account", html)
        self.assertIn("https://example.test/patient/start#action=activation", html)
        link = next(word for word in plain.split() if word.startswith("https://example.test/patient/start"))
        self.assertEqual(urlsplit(link).query, "")
        self.assertEqual(parse_qs(urlsplit(link).fragment)["token"], ["demo-token-not-valid"])
        self.assertIn("Ask your clinic", plain)
        self.assertIn("\nActivation token (copy only the line below):\ndemo-token-not-valid\n", plain)
        self.assertIn('>demo-token-not-valid</div>', html)
        self.assertIn('user-select:all', html)

    def test_claim_is_existing_account_not_new_registration(self):
        _, plain, html = build_patient_mail("demo-token-not-valid", "claim")
        self.assertIn("existing patient account", plain)
        self.assertIn("sign in", plain)
        self.assertIn("1 hour", html)
        self.assertNotIn("Choose a password", plain)
        self.assertNotIn("activation token", plain)
        self.assertNotIn('user-select:all', html)

    def test_reset_instructions(self):
        _, plain, html = build_patient_mail("demo-token-not-valid", "reset")
        self.assertIn("new password", plain)
        self.assertIn("Forgot password?", plain)
        self.assertIn("1 hour", plain)
        self.assertIn("\nReset token (copy only the line below):\ndemo-token-not-valid\n", plain)
        self.assertIn('>demo-token-not-valid</div>', html)

    def test_html_escapes_token(self):
        _, _, html = build_patient_mail('<img src=x onerror="alert(1)">', "activation")
        self.assertNotIn('<img src=x', html)
        self.assertIn("&lt;img", html)

    def test_download_url_only_https_without_credentials(self):
        for bad in ("javascript:alert(1)", "http://example.test/app.apk", "https://user:pass@example.test/app.apk", "//example.test/app.apk", "https://[broken/app.apk", "https://example.test/\napp.apk"):
            with self.subTest(bad=bad), patch.dict(os.environ, {"PATIENT_APP_DOWNLOAD_URL": bad}):
                self.assertEqual(onboarding_settings(), {"download_url": ""})
        with patch.dict(os.environ, {"PATIENT_APP_DOWNLOAD_URL": "https://example.test/app.apk"}):
            self.assertEqual(onboarding_settings()["download_url"], "https://example.test/app.apk")
            self.assertIn("Get the Android app", build_patient_mail("demo-token-not-valid", "activation")[2])


if __name__ == "__main__":
    unittest.main()
