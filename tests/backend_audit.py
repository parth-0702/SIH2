"""End-to-end API checks with real SQLite, OpenCV, routing, placeholder and PDF.

Uses isolated temporary storage; does not modify the developer's database.
"""
import io
import os
import sys
import tempfile
import uuid
from types import SimpleNamespace
import unittest
from pathlib import Path
from contextlib import redirect_stdout

ROOT = Path(__file__).resolve().parents[1]
scratch = SimpleNamespace(name=str(ROOT / 'tmp' / ('audit-' + uuid.uuid4().hex)))
Path(scratch.name).mkdir(parents=True)
os.environ['DB_PATH'] = str(Path(scratch.name) / 'test.db')
os.environ['UPLOAD_DIR'] = str(Path(scratch.name) / 'uploads')
sys.path.insert(0, str(ROOT / 'services/backend'))
import cv2
import numpy as np
from app import app, is_urgent
from db import db, init_db
from seed import seed
from routing import assign_doctor, haversine_km
from model_service import predict
from config import MAX_UPLOAD_BYTES


def fixture():
    rng = np.random.default_rng(42)
    pixels = np.zeros((512, 512, 3), dtype=np.uint8)
    yy, xx = np.ogrid[:512, :512]
    mask = (xx - 256)**2 + (yy - 256)**2 <= 220**2
    texture = rng.integers(75, 205, (512, 512, 3), dtype=np.uint8)
    pixels[mask] = texture[mask]
    cv2.circle(pixels, (256, 256), 220, (180, 180, 180), 4)
    return cv2.imencode('.png', pixels)[1].tobytes()


class BackendAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with redirect_stdout(io.StringIO()) as out:
            seed()
        cls.seed_output = out.getvalue()
        app.config['TESTING'] = True
        cls.photo = fixture()
        (ROOT / 'tmp/audit').mkdir(parents=True, exist_ok=True)
        (ROOT / 'tmp/audit/synthetic-quality-fixture.png').write_bytes(cls.photo)
        cls.hw = cls.login('priya.hw', os.environ['DEMO_WORKER_PASSWORD'], 'health_worker')
        cls.other_hw = cls.login('ravi.hw', os.environ['DEMO_WORKER_PASSWORD'], 'health_worker')
        cls.doc = cls.login('arjun.doc', os.environ['DEMO_DOCTOR_PASSWORD'], 'doctor')
        cls.other_doc = cls.login('sunita.doc', os.environ['DEMO_DOCTOR_PASSWORD'], 'doctor')

    @staticmethod
    def login(username, password, role):
        client = app.test_client()
        response = client.post('/api/login', json={'username':username,'password':password,'role':role})
        assert response.status_code == 200, response.json
        return client

    def setUp(self):
        with db() as conn:
            conn.execute('DELETE FROM case_events')
            conn.execute('DELETE FROM cases')

    def submit(self, client=None, photo=None, **changes):
        from geocoding import _signed_results
        token = _signed_results([{'place_id':'test','display_name':'Test centre, India','latitude':17.385,'longitude':78.4867,'provider':'test'}], 'Test centre')[0]['token']
        data = dict(patient_name='Audit <patient>', patient_mobile='9876543210', patient_place='Test centre', patient_age='45', place_token=token, consent='true')
        data.update(changes)
        data['photo'] = (io.BytesIO(self.photo if photo is None else photo), 'test.png', 'image/png')
        return (client or self.hw).post('/api/hw/submit', data=data)

    def test_seed_hashes_role_login_and_repeatability(self):
        with db() as conn:
            users = list(conn.execute('SELECT * FROM users'))
        self.assertEqual(sum(u['role']=='health_worker' for u in users), 3)
        self.assertEqual(sum(u['role']=='doctor' for u in users), 4)
        self.assertTrue(all(u['password'].startswith('$2') and u['latitude'] and u['longitude'] for u in users))
        self.assertNotIn(os.environ['DEMO_DOCTOR_PASSWORD'], self.seed_output)
        self.assertNotIn('password', self.hw.get('/api/me').json)
        self.assertEqual(app.test_client().post('/api/login', json={'username':'priya.hw','password':os.environ['DEMO_WORKER_PASSWORD'],'role':'doctor'}).status_code, 401)
        c = self.submit().json
        with redirect_stdout(io.StringIO()): seed()
        self.assertEqual(self.hw.get('/api/hw/cases/'+c['id']).status_code, 200)

    def test_screening_review_referral_and_pdf(self):
        response = self.submit()
        self.assertEqual(response.status_code, 201, response.json)
        case = response.json
        self.assertEqual(case['status'], 'Pending')
        self.assertTrue(case['consent_at'])
        self.assertTrue(case['qc_passed'])
        self.assertIn('No SMS', case['notification'])
        path = '/api/doc/cases/' + case['id']
        self.assertEqual(self.doc.get(path).status_code, 200)
        for client, prefix in [(self.hw, '/api/hw/cases/'), (self.doc, '/api/doc/cases/')]:
            for kind in ['photo','heatmap']:
                self.assertEqual(client.get(prefix+case['id']+'/image?type='+kind).status_code, 200)
            pdf = client.get(prefix+case['id']+'/pdf')
            self.assertEqual(pdf.status_code, 200)
            self.assertTrue(pdf.data.startswith(b'%PDF'))
        review = self.doc.post(path+'/review', json={'action':'review','doctor_grade':case['ai_grade'],'doctor_note':'Confirmed in test <not clinical>'})
        self.assertEqual(review.json['status'], 'Reviewed')
        self.assertEqual(self.hw.get('/api/hw/cases').json[0]['status'], 'Reviewed')
        review = self.doc.post(path+'/review', json={'action':'refer','doctor_grade':4,'doctor_note':'Override for test','referral_note':'Test referral & follow-up'})
        self.assertEqual(review.json['status'], 'Referred')
        self.assertEqual(self.hw.get('/api/hw/cases').json[0]['doctor_grade'], 4)
        events = self.doc.get(path).json['events']
        self.assertTrue({'consent_recorded','submitted','review','refer'} <= {e['event_type'] for e in events})
        (ROOT/'tmp/audit/reviewed-case.pdf').write_bytes(self.doc.get(path+'/pdf').data)

    def test_validation_and_actual_quality_rejection(self):
        for changes in [{'consent':'false'}, {'patient_mobile':'abc9876543210'}, {'patient_mobile':'１２３４５６７８９０'}, {'patient_age':'0'}, {'diabetes_duration':'-2'}]:
            self.assertEqual(self.submit(**changes).status_code, 400)
        self.assertEqual(self.submit(photo=b'fake PNG').status_code, 415)
        self.assertEqual(self.submit(photo=b'x'*(MAX_UPLOAD_BYTES+1)).status_code, 413)
        for intensity in [0, 128, 255]:
            bad = cv2.imencode('.png', np.full((512,512,3),intensity,np.uint8))[1].tobytes()
            response = self.submit(photo=bad)
            self.assertEqual(response.status_code, 422, response.json)
            self.assertIn('retake', response.json['message'].lower())
            self.assertFalse(response.json['qc']['passed'])
        self.assertEqual(self.hw.get('/api/hw/cases').json, [])

    def test_all_protected_routes_and_ownership(self):
        case = self.submit().json
        cid = case['id']
        anonymous = app.test_client()
        for rule in app.url_map.iter_rules():
            if not rule.rule.startswith('/api/') or rule.rule in ['/api/login','/api/logout']:
                continue
            url = rule.rule.replace('<case_id>',cid)
            method = next(m for m in rule.methods if m not in ['OPTIONS','HEAD'])
            self.assertEqual(anonymous.open(url,method=method).status_code,401,url)
        self.assertEqual(self.hw.get('/api/doc/cases').status_code,403)
        self.assertEqual(self.doc.get('/api/hw/cases').status_code,403)
        self.assertEqual(self.doc.post('/api/simulate').status_code,403)
        self.assertEqual(self.doc.delete('/api/simulate/clear').status_code,403)
        for client, prefix in [(self.other_hw,'/api/hw/cases/'),(self.other_doc,'/api/doc/cases/')]:
            for suffix in ['', '/pdf','/image','/image?type=heatmap']:
                self.assertEqual(client.get(prefix+cid+suffix).status_code,404)
        self.assertEqual(self.other_doc.post('/api/doc/cases/'+cid+'/review',json={'action':'review','doctor_grade':0}).status_code,404)
        self.assertEqual(self.other_doc.get('/api/doc/cases').json['cases'],[])
        for value in [None, [], {}, True, 2.5, '2', 7]:
            self.assertEqual(self.doc.post('/api/doc/cases/'+cid+'/review',json={'action':'review','doctor_grade':value}).status_code,400)

    def test_routing_overflow_urgency_and_queue_order(self):
        self.assertAlmostEqual(haversine_km(0,0,0,1),111.195,places=2)
        self.assertFalse(is_urgent(2,0.6))
        self.assertTrue(is_urgent(3,0.9))
        self.assertTrue(is_urgent(0,0.59))
        with db() as conn:
            nearest = conn.execute("SELECT id FROM users WHERE username='arjun.doc'").fetchone()[0]
        for i in range(11):
            c = self.submit(patient_name=f'Overflow {i}').json
            if i < 10: self.assertEqual(c['assigned_doctor_id'],nearest)
            else:
                self.assertNotEqual(c['assigned_doctor_id'],nearest)
                self.assertIn('queue full (10 pending)',c['routing_note'])
        with db() as conn:
            ids = [r[0] for r in conn.execute('SELECT id FROM cases WHERE assigned_doctor_id=?',(nearest,))]
            conn.execute("UPDATE cases SET urgent=0, submitted_at='2026-01-01 00:00:00'")
            conn.execute("UPDATE cases SET urgent=1, submitted_at='2026-02-01 00:00:00' WHERE id=?",(ids[-1],))
        rows = self.doc.get('/api/doc/cases').json['cases']
        self.assertEqual(rows[0]['id'],ids[-1])
        self.assertEqual(rows, sorted(rows,key=lambda c:(-c['urgent'],c['submitted_at'])))

    def test_simulation_runs_routing_and_clear_is_scoped(self):
        real = self.submit().json
        result = self.hw.post('/api/simulate')
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json['total'],100)
        self.assertEqual(sum(d['assigned'] for d in result.json['distribution']),100)
        self.assertGreater(result.json['overflow_count'],0)
        self.assertTrue(any('All doctors at capacity' in r['routing_note'] for r in result.json['results']))
        rows = self.hw.get('/api/hw/cases').json
        self.assertEqual(sum(c['simulated'] for c in rows),100)
        self.assertTrue(all(not c['qc_passed'] for c in rows if c['simulated']))
        simulated = next(c for c in rows if c['simulated'])
        (ROOT/'tmp/audit/simulated-case.pdf').write_bytes(self.hw.get('/api/hw/cases/'+simulated['id']+'/pdf').data)
        self.assertEqual(self.submit().json['assigned_doctor_id'],real['assigned_doctor_id'])
        self.assertEqual(self.other_hw.post('/api/simulate').status_code,200)
        self.assertEqual(self.hw.delete('/api/simulate/clear').status_code,200)
        self.assertEqual(sum(c['simulated'] for c in self.hw.get('/api/hw/cases').json),0)
        self.assertEqual(len(self.other_hw.get('/api/hw/cases').json),100)
        self.assertEqual(self.hw.get('/api/hw/cases/'+real['id']).status_code,200)

    def test_placeholder_is_repeatable_by_image_content(self):
        a=Path(scratch.name)/'a.png'; b=Path(scratch.name)/'b.png'
        a.write_bytes(self.photo); b.write_bytes(self.photo)
        first,second=predict(str(a)),predict(str(b))
        self.assertEqual(first['grade'],second['grade'])
        self.assertEqual(first['confidence'],second['confidence'])
        self.assertTrue(Path(first['heatmap_path']).is_file())


if __name__ == '__main__':
    unittest.main(verbosity=2)
