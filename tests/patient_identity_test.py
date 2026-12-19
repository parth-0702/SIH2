"""R4.4 storage and migration regressions with an isolated database."""
import os
from pathlib import Path
import secrets
import sys
import unittest
from unittest.mock import patch

import mongomock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/backend"))

from case_identity import FIELDS, read_identity, replace_identity
from migrate_patient_identity import migrate
from private_records import PrivateDataUnavailable, invitation_email, patient_account_identity, unseal


class PatientIdentityTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().identity_test
        settings = patch.dict(os.environ, {"PATIENT_DATA_KEY": secrets.token_urlsafe(32)})
        settings.start()
        self.addCleanup(settings.stop)

    def test_migration_is_repeatable_and_preserves_authorized_reads(self):
        self.db.cases.insert_one({"id": "case-a", "patient_name": "Synthetic Patient",
                                  "patient_email": "legacy@example.test", "patient_mobile": "1234567890",
                                  "patient_latitude": 17.3, "geocoding_place_id": "location-a"})
        self.db.users.insert_one({"id": 1, "role": "patient", "username": "patient:patient-a",
                                  "patient_id": "patient-a", "patient_email": "legacy@example.test",
                                  "name": "Synthetic Patient"})
        self.db.patient_invitations.insert_one({"patient_id": "patient-a", "email": "legacy@example.test"})
        self.db.notifications.insert_one({"id": "mail-a", "to_email": "legacy@example.test",
                                          "body_html": "Hello Synthetic Patient", "subject": "Screening"})
        self.db.auth_attempts.insert_one({"key": "login:::1:legacy@example.test"})
        self.db["fs.files"].insert_one({"filename": "patient-full-name.png",
                                        "metadata": {"case_id": "case-a", "type": "photo", "original_path": "name.png"}})
        self.assertEqual(migrate(self.db)["cases"], 1)
        self.assertEqual(self.db.case_identities.count_documents({}), 0)
        self.assertFalse(any(migrate(self.db, apply=True).values()))
        self.assertFalse(any(migrate(self.db, apply=True).values()))
        self.assertEqual(self.db.case_identities.count_documents({}), 1)
        case = self.db.cases.find_one()
        identity = read_identity(self.db, case)
        self.assertFalse(set(case) & set(FIELDS))
        self.assertEqual(identity["patient_name"], "Synthetic Patient")
        self.assertEqual(identity["patient_latitude"], 17.3)
        account = self.db.users.find_one()
        self.assertNotIn("name", account)
        self.assertNotIn("patient_email", account)
        self.assertEqual(patient_account_identity(account)["patient_email"], "legacy@example.test")
        invite = self.db.patient_invitations.find_one()
        self.assertNotIn("email", invite)
        self.assertEqual(invitation_email(invite), "legacy@example.test")
        mail = self.db.notifications.find_one()
        self.assertNotIn("to_email", mail)
        self.assertNotIn("body_html", mail)
        self.assertEqual(unseal("notification", mail["id"], mail["delivery_payload"])["to_email"], "legacy@example.test")
        self.assertNotIn("@", self.db.auth_attempts.find_one()["key"])
        self.assertEqual(self.db["fs.files"].find_one()["filename"], "case-a-photo")
        self.assertNotIn("original_path", self.db["fs.files"].find_one()["metadata"])

    def test_case_ciphertext_is_bound_to_its_case_and_rejects_wrong_key(self):
        self.db.cases.insert_many([{"id": "case-a"}, {"id": "case-b"}])
        first = self.db.cases.find_one({"id": "case-a"})
        self.assertTrue(replace_identity(self.db, first, {"patient_name": "Synthetic A"}))
        self.assertFalse(replace_identity(self.db, first, {"patient_name": "Stale edit"}))
        first = self.db.cases.find_one({"id": "case-a"})
        self.assertEqual(self.db.case_identities.count_documents({}), 1)
        self.assertEqual(read_identity(self.db, first)["patient_name"], "Synthetic A")
        with patch.dict(os.environ, {"PATIENT_DATA_KEY": secrets.token_urlsafe(32)}):
            with self.assertRaises(PrivateDataUnavailable):
                read_identity(self.db, first)
        self.db.case_identities.update_one({"_id": first["identity_ref"]}, {"$set": {"case_id": "case-b"}})
        with self.assertRaises(PrivateDataUnavailable):
            read_identity(self.db, {**first, "id": "case-b"})
