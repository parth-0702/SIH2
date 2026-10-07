"""Routing contracts for patient-coordinate assignment and audit details."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

from routing import assign_doctor


class Users:
    def __init__(self, rows):
        self.rows = rows

    def find(self, query, projection):
        return [dict(row) for row in self.rows if row["role"] == query["role"]]


class Cases:
    def __init__(self, pending):
        self.pending = pending

    def count_documents(self, query):
        return self.pending.get(query["assigned_doctor_id"], 0)


class Database:
    def __init__(self, doctors, pending=None):
        self.users = Users(doctors)
        self.cases = Cases(pending or {})


class PatientLocationRoutingTest(unittest.TestCase):
    def setUp(self):
        self.doctors = [
            {"id": 1, "role": "doctor", "name": "West", "place_name": "West Hospital", "latitude": 0.0, "longitude": 0.0},
            {"id": 2, "role": "doctor", "name": "East", "place_name": "East Hospital", "latitude": 0.0, "longitude": 10.0},
        ]

    def test_patient_coordinates_change_the_assigned_doctor(self):
        database = Database(self.doctors)
        west = assign_doctor(0.0, 0.1, db=database, return_details=True)
        east = assign_doctor(0.0, 9.9, db=database, return_details=True)
        self.assertEqual(west[0], 1)
        self.assertEqual(east[0], 2)
        self.assertLess(west[2]["distance_km"], 12)
        self.assertFalse(west[2]["fallback"])

    def test_nearest_full_queue_is_skipped_and_audited(self):
        database = Database(self.doctors, pending={1: 10, 2: 1})
        doctor_id, note, details = assign_doctor(0.0, 0.1, db=database, return_details=True)
        self.assertEqual(doctor_id, 2)
        self.assertIn("queue full", note)
        self.assertEqual(details["pending_count"], 1)
        self.assertTrue(details["skipped"])


if __name__ == "__main__":
    unittest.main()
