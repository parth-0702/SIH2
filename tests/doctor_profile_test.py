"""Profile persistence and routing integration, using an isolated database."""
import os
import sys
import uuid
from types import SimpleNamespace
import unittest
from pathlib import Path

scratch = SimpleNamespace(name=str(Path(__file__).resolve().parents[1] / "tmp" / ("profile-test-" + uuid.uuid4().hex)))
Path(scratch.name).mkdir(parents=True)
os.environ["DB_PATH"] = str(Path(scratch.name) / "profile.db")
os.environ["UPLOAD_DIR"] = str(Path(scratch.name) / "uploads")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/backend"))
from app import app
from auth import make_token
from db import db, init_db
from routing import assign_doctor


class DoctorProfileTest(unittest.TestCase):
    def setUp(self):
        init_db()
        with db() as conn:
            conn.execute("DELETE FROM case_events")
            conn.execute("DELETE FROM cases")
            conn.execute("DELETE FROM users")
            for uid, role, lat in [(1, 'doctor', 0), (2, 'doctor', 1), (3, 'health_worker', 0)]:
                conn.execute("INSERT INTO users(id,name,username,password,role,place_name,latitude,longitude) VALUES(?,?,?,?,?,?,?,?)",
                             (uid, f'Person {uid}', f'user{uid}', 'private-hash', role, f'Hospital {uid}', lat, 0))
            conn.execute("""INSERT INTO cases(id,health_worker_id,assigned_doctor_id,patient_name,
                         patient_mobile,patient_place,patient_age,image_path)
                         VALUES('existing',3,1,'Patient','1234567890','Centre',40,'test.png')""")
        self.client = app.test_client()
        self.headers = {'Authorization': f'Bearer {make_token(1, "doctor")}'}
        self.profile = dict(name='Dr. Updated', place_name='New Hospital', city='New City', region='New State',
                            specialty='Ophthalmology', contact_phone='+91 9876543210', latitude=60, longitude=70)

    def test_permissions_and_private_fields(self):
        self.assertEqual(self.client.get('/api/doc/profile').status_code, 401)
        hw = {'Authorization': f'Bearer {make_token(3, "health_worker")}'}
        for method in ('get', 'put'):
            self.assertEqual(getattr(self.client, method)('/api/doc/profile', headers=hw, json=self.profile).status_code, 403)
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
        with db() as conn:
            self.assertEqual(conn.execute("SELECT assigned_doctor_id FROM cases WHERE id='existing'").fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT name FROM users WHERE id=2').fetchone()[0], 'Person 2')
            self.assertEqual(conn.execute('SELECT username FROM users WHERE id=1').fetchone()[0], 'user1')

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
        init_db()
        init_db()
        with db() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM users').fetchone()[0], 3)
            self.assertEqual(conn.execute('SELECT city FROM users WHERE id=1').fetchone()[0], '')


if __name__ == '__main__':
    unittest.main()
