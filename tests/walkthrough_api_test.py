"""Unit tests for async Doctor Retina Walkthrough + D-ID lip-sync API."""
from __future__ import annotations

import io
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import mongomock
from flask import Flask
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1] / "services" / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import auth  # noqa: E402
import walkthrough_api  # noqa: E402


def _make_png_bytes(width: int = 200, height: int = 200) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (38, 116, 111)).save(buf, format="PNG")
    return buf.getvalue()


class WalkthroughApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.client_mock = mongomock.MongoClient()
        self.db = self.client_mock["netrascreen_test"]
        self.db.users.insert_many([
            {"id": 1, "name": "Dr. Asha Rao", "role": "doctor", "place_name": "PHC Clinic", "session_version": 0},
            {"id": 2, "name": "Dr. Other", "role": "doctor", "place_name": "City Hospital", "session_version": 0},
            {"id": 3, "name": "Worker One", "role": "health_worker", "place_name": "Camp A", "session_version": 0},
            {"id": 10, "name": "Patient One", "role": "patient", "patient_id": "pat-1", "session_version": 0},
            {"id": 11, "name": "Patient Two", "role": "patient", "patient_id": "pat-2", "session_version": 0},
        ])
        self.db.cases.insert_many([
            {
                "id": "case-pending",
                "assigned_doctor_id": 1,
                "patient_id": "pat-1",
                "status": "Pending",
            },
            {
                "id": "case-reviewed",
                "assigned_doctor_id": 1,
                "patient_id": "pat-1",
                "status": "Reviewed",
            },
        ])

        self.app = Flask(__name__)
        self.app.config["TESTING"] = True
        self.app.register_blueprint(walkthrough_api.bp)
        self.http = self.app.test_client()

        # Simple in-memory replacement for GridFS helper functions used by walkthrough_api
        self.blob_store: dict[str, tuple[bytes, str, str]] = {}
        self._counter = 0

        def fake_save(_db, data: bytes, filename: str, content_type: str, metadata=None):
            self._counter += 1
            fid = f"fid-{self._counter}"
            self.blob_store[fid] = (data, filename, content_type)
            return fid

        def fake_get(_db, file_id=None, case_id=None, image_type=None):
            if not file_id:
                return None
            return self.blob_store.get(file_id)

        self.patches = [
            patch.object(walkthrough_api, "get_db", return_value=self.db),
            patch.object(auth, "get_db", return_value=self.db),
            patch.object(walkthrough_api, "save_image_to_gridfs", side_effect=fake_save),
            patch.object(walkthrough_api, "get_image_from_gridfs", side_effect=fake_get),
        ]
        for p in self.patches:
            p.start()

        self.doc1 = {"Authorization": f"Bearer {auth.make_token(1, 'doctor')}"}
        self.doc2 = {"Authorization": f"Bearer {auth.make_token(2, 'doctor')}"}
        self.hw = {"Authorization": f"Bearer {auth.make_token(3, 'health_worker')}"}
        self.pat1 = {"Authorization": f"Bearer {auth.make_token(10, 'patient')}"}
        self.pat2 = {"Authorization": f"Bearer {auth.make_token(11, 'patient')}"}
    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()

    def test_auth_and_role_guards(self) -> None:
        self.assertEqual(self.http.get("/api/doc/profile/photo/meta").status_code, 401)
        self.assertEqual(self.http.get("/api/doc/profile/photo/meta", headers=self.hw).status_code, 403)
        self.assertEqual(self.http.get("/api/doc/cases/case-reviewed/walkthrough", headers=self.doc2).status_code, 403)
        self.assertEqual(self.http.get("/api/v1/patient/cases/case-reviewed/walkthrough", headers=self.pat2).status_code, 404)

    def test_doctor_photo_upload_consent_and_delete(self) -> None:
        png = _make_png_bytes()
        resp = self.http.post(
            "/api/doc/profile/photo",
            headers=self.doc1,
            data={"photo": (io.BytesIO(png), "dr.png", "image/png"), "lipsync_consent": "true"},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertTrue(body["has_photo"])
        self.assertTrue(body["lipsync_consent"])

        img_resp = self.http.get("/api/doc/profile/photo", headers=self.doc1)
        self.assertEqual(img_resp.status_code, 200)
        self.assertEqual(img_resp.data, png)

        # Toggle consent off without re-uploading file
        toggle = self.http.post(
            "/api/doc/profile/photo",
            headers=self.doc1,
            data={"lipsync_consent": "false"},
            content_type="multipart/form-data",
        )
        self.assertEqual(toggle.status_code, 200)
        self.assertFalse(toggle.get_json()["lipsync_consent"])

        deleted = self.http.delete("/api/doc/profile/photo", headers=self.doc1)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.http.get("/api/doc/profile/photo", headers=self.doc1).status_code, 404)

    def test_save_walkthrough_fallback_and_access_gates(self) -> None:
        with patch.dict(os.environ, {"D_ID_API_KEY": ""}, clear=False):
            timeline = {
                "eye": "right",
                "duration_ms": 12500,
                "events": [
                    {"t": 500, "x": 0.25, "y": 0.4, "kind": "move"},
                    {"t": 2000, "x": 0.45, "y": 0.55, "kind": "pin", "label": "Macula"},
                    {"t": 3000, "x": 1.8, "y": 0.5, "kind": "move"},  # out of bounds, ignored
                ],
                "summary_note": "Follow up in 4 weeks.",
            }
            resp = self.http.post(
                "/api/doc/cases/case-reviewed/walkthrough",
                headers=self.doc1,
                data={
                    "audio": (io.BytesIO(b"fake-webm-audio"), "note.webm", "audio/webm"),
                    "timeline": json.dumps(timeline),
                    "published": "true",
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(resp.status_code, 201)
            wt = resp.get_json()
            self.assertEqual(wt["video_status"], "fallback")
            self.assertEqual(len(wt["events"]), 2)
            self.assertEqual(wt["events"][1]["label"], "Macula")

            # Pending case public report stays gated
            pending_save = self.http.post(
                "/api/doc/cases/case-pending/walkthrough",
                headers=self.doc1,
                data={
                    "audio": (io.BytesIO(b"fake-webm-audio"), "note.webm", "audio/webm"),
                    "timeline": json.dumps(timeline),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(pending_save.status_code, 201)
            for suffix in ("walkthrough", "walkthrough/media", "doctor-photo"):
                self.assertEqual(self.http.get("/api/public/report/demo/" + suffix).status_code, 404)
                self.assertEqual(self.http.get("/api/v1/patient/cases/case-pending/" + suffix, headers=self.pat1).status_code, 404)

            path = "/api/v1/patient/cases/case-reviewed/walkthrough"
            data = self.http.get(path, headers=self.pat1).get_json()["walkthrough"]
            self.assertEqual(data["summary_note"], "Follow up in 4 weeks.")
            media = data["audio_url"]
            self.assertEqual(self.http.get(media).status_code, 401)
            self.assertEqual(self.http.get(media, headers=self.pat2).status_code, 404)
            part = self.http.get(media, headers={**self.pat1, "Range": "bytes=0-3"})
            self.assertEqual(part.status_code, 206)
            self.assertEqual(part.data, b"fake")
            self.assertEqual(self.http.get(media + "&version=old", headers=self.pat1).status_code, 404)
            self.db.cases.update_one({"id": "case-reviewed"}, {"$set": {"status": "Referred"}})
            self.assertEqual(self.http.get(media, headers=self.pat1).status_code, 200)
            self.db.walkthroughs.update_one({"case_id": "case-reviewed"}, {"$set": {"published": False}})
            self.assertEqual(self.http.get(media, headers=self.pat1).status_code, 404)

    def test_mocked_did_lipsync_stores_mp4_without_leaking_key(self) -> None:
        secret_key = "test-did-secret-do-not-leak"
        fake_mp4 = b"\x00\x00\x00\x18ftypmp42" + b"video-bytes"

        # Upload doctor photo with consent
        self.http.post(
            "/api/doc/profile/photo",
            headers=self.doc1,
            data={"photo": (io.BytesIO(_make_png_bytes()), "dr.png", "image/png"), "lipsync_consent": "true"},
            content_type="multipart/form-data",
        )

        with patch.dict(os.environ, {"D_ID_API_KEY": secret_key}, clear=False), \
             patch.object(walkthrough_api, "generate_did_lipsync_video", return_value=(fake_mp4, "tlk_123")):
            resp = self.http.post(
                "/api/doc/cases/case-reviewed/walkthrough",
                headers=self.doc1,
                data={
                    "audio": (io.BytesIO(b"fake-webm-audio"), "note.webm", "audio/webm"),
                    "timeline": json.dumps({"eye": "primary", "duration_ms": 5000, "events": []}),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(resp.status_code, 201)
            self.assertNotIn(secret_key, json.dumps(resp.get_json()))

            # Wait briefly for background daemon thread to persist MP4
            wt = None
            for _ in range(25):
                poll = self.http.get("/api/doc/cases/case-reviewed/walkthrough", headers=self.doc1).get_json()
                self.assertNotIn(secret_key, json.dumps(poll))
                wt = poll["walkthrough"]
                if wt["video_status"] == "ready":
                    break
                time.sleep(0.05)

            self.assertIsNotNone(wt)
            self.assertEqual(wt["video_status"], "ready")
            self.assertTrue(wt["has_video"])

            video = self.http.get(wt["video_url"], headers=self.doc1)
            self.assertEqual(video.status_code, 200)
            self.assertEqual(video.data, fake_mp4)
            self.assertEqual(video.mimetype, "video/mp4")
            path = "/api/v1/patient/cases/case-reviewed/walkthrough"
            patient = self.http.get(path, headers=self.pat1).get_json()["walkthrough"]
            self.assertEqual(self.http.get(patient["video_url"], headers=self.pat1).data, fake_mp4)
            for url in (patient["video_url"], patient["doctor_photo_url"]):
                self.assertEqual(self.http.get(url, headers=self.pat2).status_code, 404)

    def test_invalid_timeline_rejected(self) -> None:
        resp = self.http.post(
            "/api/doc/cases/case-reviewed/walkthrough",
            headers=self.doc1,
            data={
                "audio": (io.BytesIO(b"fake-webm-audio"), "note.webm", "audio/webm"),
                "timeline": "{not-json",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 400)

if __name__ == "__main__":
    unittest.main()
