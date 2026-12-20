"""Unit tests for async Doctor Retina Walkthrough + D-ID lip-sync API."""
from __future__ import annotations

import io
import json
import os
import sys
import time
import tempfile
import wave
import unittest
from pathlib import Path
from unittest.mock import patch

import mongomock
import numpy as np
import cv2
from flask import Flask
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1] / "services" / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import auth  # noqa: E402
import patient_api  # noqa: E402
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
                "doctor_grade": 2,
                "submitted_at": "2026-01-01",
            },
        ])

        self.app = Flask(__name__)
        self.app.config["TESTING"] = True
        self.app.register_blueprint(walkthrough_api.bp)
        self.app.register_blueprint(patient_api.bp)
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

        class _FakeGridOut(io.BytesIO):
            def __init__(self, data: bytes, fid: str, filename: str, content_type: str):
                super().__init__(data)
                self._id = fid
                self.length = len(data)
                self.filename = filename
                self.content_type = content_type

        def fake_open_stream(_db, file_id: str):
            found = self.blob_store.get(file_id)
            if not found:
                return None
            data, filename, content_type = found
            return _FakeGridOut(data, file_id, filename, content_type), filename, content_type

        self.patches = [
            patch.object(walkthrough_api, "get_db", return_value=self.db),
            patch.object(patient_api, "get_db", return_value=self.db),
            patch.object(auth, "get_db", return_value=self.db),
            patch.object(walkthrough_api, "save_image_to_gridfs", side_effect=fake_save),
            patch.object(walkthrough_api, "get_image_from_gridfs", side_effect=fake_get),
            patch.object(walkthrough_api, "open_gridfs_stream", side_effect=fake_open_stream),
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

    def test_both_eyes_saved_separately_and_photo_mode_skips_did(self) -> None:
        # Save Right eye (Audio + Camera)
        r_resp = self.http.post(
            "/api/doc/cases/case-reviewed/walkthrough",
            headers=self.doc1,
            data={
                "audio": (io.BytesIO(b"RIFFright"), "right.wav", "audio/wav"),
                "video": (io.BytesIO(b"\x00\x00\x00\x18ftypmp42right"), "right.mp4", "video/mp4"),
                "capture_mode": "camera",
                "timeline": json.dumps({"eye": "right", "duration_ms": 4000, "events": [], "summary_note": "Right eye note"}),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(r_resp.status_code, 201)
        right_wt = r_resp.get_json()

        # Upload doctor photo with consent and set D-ID key — Audio + Photo MUST still skip D-ID
        self.http.post(
            "/api/doc/profile/photo",
            headers=self.doc1,
            data={"photo": (io.BytesIO(_make_png_bytes()), "dr.png", "image/png"), "lipsync_consent": "true"},
            content_type="multipart/form-data",
        )
        with patch.dict(os.environ, {"D_ID_API_KEY": "secret-unused"}, clear=False):
            l_resp = self.http.post(
                "/api/doc/cases/case-reviewed/walkthrough",
                headers=self.doc1,
                data={
                    "audio": (io.BytesIO(b"RIFFleft"), "left.wav", "audio/wav"),
                    "capture_mode": "photo",
                    "timeline": json.dumps({"eye": "left", "duration_ms": 6000, "events": [], "summary_note": "Left eye note"}),
                },
                content_type="multipart/form-data",
            )
        self.assertEqual(l_resp.status_code, 201)
        left_wt = l_resp.get_json()
        self.assertEqual(left_wt["video_status"], "fallback")
        self.assertFalse(left_wt["has_video"])

        # Doctor gets both walkthroughs ordered right -> left
        doc_res = self.http.get("/api/doc/cases/case-reviewed/walkthrough", headers=self.doc1).get_json()
        self.assertEqual([w["eye"] for w in doc_res["walkthroughs"]], ["right", "left"])

        # Patient gets both walkthroughs and each eye's media resolves independently
        pat_res = self.http.get("/api/v1/patient/cases/case-reviewed/walkthrough", headers=self.pat1).get_json()
        self.assertEqual([w["eye"] for w in pat_res["walkthroughs"]], ["right", "left"])
        self.assertEqual(pat_res["walkthroughs"][0]["id"], right_wt["id"])
        self.assertEqual(pat_res["walkthroughs"][1]["id"], left_wt["id"])
        self.assertEqual(self.http.get(pat_res["walkthroughs"][0]["video_url"], headers=self.pat1).data, b"\x00\x00\x00\x18ftypmp42right")
        self.assertEqual(self.http.get(pat_res["walkthroughs"][1]["audio_url"], headers=self.pat1).data, b"RIFFleft")

        # Publishing a camera recording for the second eye preserves both videos.
        path = "/api/doc/cases/case-reviewed/walkthrough"
        timeline = json.dumps({"eye": "left", "duration_ms": 6000, "events": []})
        for include_video in (True, False):
            form = {"audio": (io.BytesIO(b"RIFFleft"), "left.wav", "audio/wav"),
                    "capture_mode": "camera", "timeline": timeline}
            if include_video:
                form["video"] = (io.BytesIO(b"\x00\x00\x00\x18ftypmp42left"), "left.mp4", "video/mp4")
            saved = self.http.post(path, headers=self.doc1, data=form)
            self.assertEqual(saved.status_code, 201 if include_video else 400, saved.get_json())
        both = self.http.get("/api/v1/patient/cases/case-reviewed/walkthrough", headers=self.pat1).get_json()
        self.assertEqual([w["eye"] for w in both["walkthroughs"]], ["right", "left"])
        for entry in both["walkthroughs"]:
            self.assertTrue(entry["has_video"])
            media = self.http.get(entry["video_url"], headers=self.pat1)
            self.assertEqual(media.data, b"\x00\x00\x00\x18ftypmp42" + entry["eye"].encode())
        cases = self.http.get("/api/v1/patient/cases", headers=self.pat1).get_json()["cases"]
        row = next(c for c in cases if c["id"] == "case-reviewed")
        self.assertEqual(row["walkthrough_eyes"], ["right", "left"])

        # Deleting only left eye keeps right eye intact
        self.assertEqual(self.http.delete("/api/doc/cases/case-reviewed/walkthrough?eye=left", headers=self.doc1).status_code, 200)
        after = self.http.get("/api/v1/patient/cases/case-reviewed/walkthrough", headers=self.pat1).get_json()
        self.assertEqual([w["eye"] for w in after["walkthroughs"]], ["right"])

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

    def test_gridfs_range_streaming_suffix_open_head_and_416(self) -> None:
        payload = bytes(range(256)) * 600  # 153,600 bytes (> 2 range chunks)
        resp = self.http.post(
            "/api/doc/cases/case-reviewed/walkthrough",
            headers=self.doc1,
            data={
                "audio": (io.BytesIO(b"RIFFfakewav"), "note.wav", "audio/wav"),
                "video": (io.BytesIO(payload), "cam.mp4", "video/mp4"),
                "timeline": json.dumps({"eye": "primary", "duration_ms": 5000, "events": []}),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 201)
        patient = self.http.get("/api/v1/patient/cases/case-reviewed/walkthrough", headers=self.pat1).get_json()["walkthrough"]
        video_url = patient["video_url"]

        # Full multi-chunk stream
        full = self.http.get(video_url, headers=self.pat1)
        self.assertEqual(full.status_code, 200)
        self.assertEqual(full.headers.get("Accept-Ranges"), "bytes")
        self.assertEqual(full.headers.get("Content-Length"), str(len(payload)))
        self.assertEqual(full.data, payload)
        self.assertTrue(full.headers.get("ETag"))

        # Suffix range (bytes=-100)
        suffix = self.http.get(video_url, headers={**self.pat1, "Range": "bytes=-100"})
        self.assertEqual(suffix.status_code, 206)
        self.assertEqual(suffix.headers.get("Content-Range"), f"bytes {len(payload) - 100}-{len(payload) - 1}/{len(payload)}")
        self.assertEqual(suffix.data, payload[-100:])

        # Open-ended range (bytes=70000-)
        open_end = self.http.get(video_url, headers={**self.pat1, "Range": "bytes=70000-"})
        self.assertEqual(open_end.status_code, 206)
        self.assertEqual(open_end.data, payload[70000:])

        # Out-of-bounds range -> 416
        oob = self.http.get(video_url, headers={**self.pat1, "Range": f"bytes={len(payload) + 10}-"})
        self.assertEqual(oob.status_code, 416)
        self.assertEqual(oob.headers.get("Content-Range"), f"bytes */{len(payload)}")

        # HEAD returns headers without body
        head = self.http.head(video_url, headers=self.pat1)
        self.assertEqual(head.status_code, 200)
        self.assertEqual(head.headers.get("Content-Length"), str(len(payload)))
        self.assertEqual(head.data, b"")

    def test_portrait_preview_and_published_voice_follow_speech_and_silence(self):
        self.http.post("/api/doc/profile/photo", headers=self.doc1, data={
            "photo": (io.BytesIO(_make_png_bytes()), "dr.png", "image/png")})
        sound = io.BytesIO()
        samples = np.zeros(32000, dtype="<i2")
        samples[8000:24000] = 12000 * np.sin(np.arange(16000) * .1)
        with wave.open(sound, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(samples.tobytes())
        raw = sound.getvalue()
        path = "/api/doc/cases/case-reviewed/walkthrough"
        render = path + "/photo-animation"
        form = {"x": ".5", "y": ".65", "width": ".24", "consent": "true"}
        self.assertEqual(self.http.post(render, headers=self.hw, data=form).status_code, 403)
        self.assertEqual(self.http.post(render, headers=self.doc2, data=form).status_code, 403)
        self.assertEqual(self.http.post(render, headers=self.doc1, data={}).status_code, 403)
        preview = self.http.post(render, headers=self.doc1, data={
            **form, "audio": (io.BytesIO(raw), "note.wav")})
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.mimetype, "video/webm")
        self.assertIsNone(self.db.walkthroughs.find_one({}))
        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "preview.webm"
            clip.write_bytes(preview.data)
            reader = cv2.VideoCapture(str(clip))
            try:
                self.assertAlmostEqual(reader.get(cv2.CAP_PROP_FPS), 25)
                frames = []
                while True:
                    ok, frame = reader.read()
                    if not ok:
                        break
                    frames.append(frame[208:216, 150:170].mean())
                self.assertEqual(len(frames), 50)
                self.assertLess(frames[25], frames[2] - 20)
                self.assertAlmostEqual(frames[2], frames[-2], delta=5)
            finally:
                reader.release()
        saved = self.http.post(path, headers=self.doc1, data={
            "audio": (io.BytesIO(raw), "note.wav"), "timeline": '{"duration_ms":2000}'})
        form["version"] = saved.get_json()["id"]
        self.assertEqual(self.http.post(render, headers=self.doc1,
                         data={**form, "x": "nan"}).status_code, 400)
        self.assertEqual(self.http.post(render, headers=self.doc1, data=form).status_code, 200)
        self.assertEqual(self.http.post(render, headers=self.doc1, data=form).status_code, 409)
        patient = self.http.get("/api/v1/patient/cases/case-reviewed/walkthrough",
                                headers=self.pat1).get_json()["walkthrough"]
        self.assertEqual(patient["lipsync_provider"], "local")
        self.assertEqual(self.http.get(patient["audio_url"], headers=self.pat1).data, raw)
        self.assertEqual(self.http.get(patient["video_url"], headers=self.pat1).mimetype, "video/webm")
        self.assertEqual(self.http.get(patient["video_url"], headers=self.pat2).status_code, 404)

    def test_camera_video_walkthrough_ready_immediately(self) -> None:
        fake_mp4 = b"\x00\x00\x00\x18ftypmp42" + b"camera-video"
        timeline = {
            "eye": "left",
            "duration_ms": 8000,
            "events": [
                {"t": 500, "x": 0.4, "y": 0.5, "kind": "move"},
                {"t": 1200, "x": 0.5, "y": 0.5, "r": 0.12, "kind": "circle", "label": "Macula zone"},
            ],
            "summary_note": "Direct camera walkthrough.",
        }
        with patch.dict(os.environ, {"D_ID_API_KEY": ""}, clear=False):
            resp = self.http.post(
                "/api/doc/cases/case-reviewed/walkthrough",
                headers=self.doc1,
                data={
                    "audio": (io.BytesIO(b"RIFFfakewav"), "walkthrough.wav", "audio/wav"),
                    "video": (io.BytesIO(fake_mp4), "cam.mp4", "video/mp4"),
                    "timeline": json.dumps(timeline),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(resp.status_code, 201)
            body = resp.get_json()
            self.assertEqual(body["video_status"], "ready")
            self.assertTrue(body["has_video"])
            self.assertEqual(body["lipsync_provider"], "camera")
            self.assertEqual(body["events"][1]["kind"], "circle")
            self.assertEqual(body["events"][1]["r"], 0.12)

            # Retry D-ID must not accidentally overwrite a direct camera video
            retry = self.http.post("/api/doc/cases/case-reviewed/walkthrough/retry-lipsync", headers=self.doc1)
            self.assertEqual(retry.status_code, 400)

            patient = self.http.get("/api/v1/patient/cases/case-reviewed/walkthrough", headers=self.pat1).get_json()["walkthrough"]
            self.assertEqual(patient["lipsync_provider"], "camera")
            self.assertEqual(self.http.get(patient["video_url"], headers=self.pat1).data, fake_mp4)
            self.assertEqual(self.http.get(patient["video_url"], headers=self.pat2).status_code, 404)

    def test_did_payload_uses_natural_fluent_config(self) -> None:
        captured: dict = {}

        def fake_upload(endpoint, _field, _filename, _ctype, _raw, _key):
            return "https://d-id.example/" + endpoint.rsplit("/", 1)[-1]

        def fake_json(method, url, _key, payload=None, timeout=30):
            if method == "POST" and url.endswith("/talks"):
                captured.update(payload or {})
                return {"id": "tlk_natural"}
            return {"status": "done", "result_url": "https://d-id.example/out.mp4"}

        class _FakeResp:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return False
            def read(self):
                return b"mp4-output"

        with patch.object(walkthrough_api, "_did_upload", side_effect=fake_upload), \
             patch.object(walkthrough_api, "_did_json_request", side_effect=fake_json), \
             patch.object(walkthrough_api.urllib.request, "urlopen", return_value=_FakeResp()):
            video_bytes, talk_id = walkthrough_api.generate_did_lipsync_video(
                photo_bytes=b"png",
                photo_mime="image/png",
                audio_bytes=b"wav",
                audio_mime="audio/wav",
                api_key="secret-key",
                poll_interval=0,
                max_polls=2,
            )
        self.assertEqual(video_bytes, b"mp4-output")
        self.assertEqual(talk_id, "tlk_natural")
        self.assertEqual(captured, {
            "source_url": "https://d-id.example/images",
            "script": {"type": "audio", "audio_url": "https://d-id.example/audios"},
            "config": {"pad_audio": 0.0},
        })

    def test_did_error_sanitizes_key_and_recovers_stale_processing(self) -> None:
        err = walkthrough_api.urllib.error.HTTPError(
            "https://api.d-id.com/talks",
            400,
            "Bad Request",
            {},
            io.BytesIO(b'{"description":"Face not detected for key secret-did-token"}'),
        )
        msg = walkthrough_api._extract_did_error_message(err, "secret-did-token")
        self.assertIn("Face not detected", msg)
        self.assertNotIn("secret-did-token", msg)

        self.db.walkthroughs.insert_one({
            "id": "stale-wt",
            "case_id": "case-reviewed",
            "doctor_id": 1,
            "video_status": "processing",
            "updated_at": "2020-01-01T00:00:00+00:00",
            "published": True,
        })
        res = self.http.get("/api/doc/cases/case-reviewed/walkthrough", headers=self.doc1).get_json()["walkthrough"]
        self.assertEqual(res["video_status"], "failed")
        self.assertIn("timed out", res["video_error"].lower())


if __name__ == "__main__":
    unittest.main()
