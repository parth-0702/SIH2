"""Profile persistence and routing integration, using an isolated database."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/backend"))
from app import app
from auth import make_token
from db import init_db, set_test_db
import mongomock
from routing import assign_doctor


class DoctorProfileTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().doctor_profile_test
        set_test_db(self.db)
        self.addCleanup(set_test_db, None)
        init_db(self.db)
        for uid, role, lat in [(1, 'doctor', 0), (2, 'doctor', 1), (3, 'health_worker', 0)]:
            self.db.users.insert_one(dict(id=uid, name=f'Person {uid}', username=f'user{uid}', password='private-hash',
                role=role, place_name=f'Hospital {uid}', city='', latitude=lat, longitude=0))
        self.db.cases.insert_one(dict(id='existing', health_worker_id=3, assigned_doctor_id=1,
            patient_name='Patient', patient_mobile='1234567890', patient_place='Centre', patient_age=40,
            image_path='test.png', status='Pending'))
        self.client = app.test_client()
        self.headers = {'Authorization': f'Bearer {make_token(1, "doctor")}'}
        self.profile = dict(name='Dr. Updated', place_name='New Hospital', city='New City', region='New State',
                            specialty='Ophthalmology', contact_phone='+91 9876543210', latitude=60, longitude=70)

    def test_permissions_and_private_fields(self):
        self.assertEqual(self.client.get('/api/doc/profile').status_code, 401)
        hw = {'Authorization': f'Bearer {make_token(3, "health_worker")}'}
        for method in ('get', 'put'):
            self.assertEqual(getattr(self.client, method)('/api/doc/profile', headers=hw, json=self.profile if method != "get" else None).status_code, 403)
        data = self.client.get('/api/doc/profile', headers=self.headers).json
        self.assertNotIn('password', data)
        self.assertEqual(data['id'], 1)

    def test_save_changes_new_assignment_only_and_cannot_edit_another_user(self):
        self.assertEqual(assign_doctor(0, 0)[0], 1)
        result = self.client.put('/api/doc/profile', headers=self.headers,
                                 json={**self.profile, 'id': 2, 'role': 'health_worker', 'username': 'hijacked'})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json['id'], 1)
        self.assertEqual(result.json['role'], 'doctor')
        self.assertEqual(assign_doctor(0, 0)[0], 2)
        self.assertEqual(self.client.get('/api/me', headers=self.headers).json['city'], 'New City')
        self.assertEqual(self.db.cases.find_one({'id': 'existing'})['assigned_doctor_id'], 1)
        self.assertEqual(self.db.users.find_one({'id': 2})['name'], 'Person 2')
        self.assertEqual(self.db.users.find_one({'id': 1})['username'], 'user1')

    def test_invalid_updates_are_atomic(self):
        invalid = [('latitude', 91), ('longitude', -181), ('latitude', True), ('latitude', float('nan')),
                   ('longitude', float('inf')), ('latitude', ''), ('city', '  '), ('name', []),
                   ('contact_phone', 'invalid-phone'), ('specialty', 'x' * 121)]
        for field, value in invalid:
            with self.subTest(field=field, value=value):
                res = self.client.put('/api/doc/profile', headers=self.headers, json={**self.profile, field: value})
                self.assertEqual(res.status_code, 400)
                self.assertEqual(self.client.get('/api/doc/profile', headers=self.headers).json['name'], 'Person 1')
        self.assertEqual(self.client.put('/api/doc/profile', headers=self.headers, json=[]).status_code, 400)

    def test_migration_is_repeatable_and_keeps_data(self):
        init_db(self.db)
        init_db(self.db)
        self.assertEqual(self.db.users.count_documents({}), 3)
        self.assertEqual(self.db.users.find_one({'id': 1})['city'], '')


if __name__ == '__main__':
    unittest.main()
