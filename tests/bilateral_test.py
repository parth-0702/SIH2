"""Bilateral case lifecycle with isolated Mongo/GridFS and deterministic inference."""
import io
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import mongomock
from mongomock.gridfs import enable_gridfs_integration
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/backend"))
os.environ.update(MONGODB_URI="", SECRET_KEY="isolated-local-test-key-for-eye-capture", ENVIRONMENT="development")
import app as server
from auth import make_token
from db import set_test_db


def png(color, mirrored=False):
    image = Image.new("RGB", (48, 48), color)
    image.putpixel((0, 0), (0, 0, 0))
    if mirrored:
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


RIGHT, LEFT = png("red"), png("blue")
PASS = dict(passed=True, blur=42, circle=True, brightness=118, message="OK", issue_codes=[])


def predict(data):
    grade, confidence = (1, .52) if data == RIGHT else (2, .87)
    return dict(grade=grade, confidence=confidence, heatmap_bytes=data, model_mode="trained",
                model_version="test", model_calibrated=False, explanation_type="gradcam")


class BilateralTest(unittest.TestCase):
    def setUp(self):
        enable_gridfs_integration()
        self.db = mongomock.MongoClient().bilateral
        set_test_db(self.db)
        self.addCleanup(set_test_db, None)
        self.client = server.app.test_client()
        self.headers = {}
        for uid, role in [(1, "health_worker"), (2, "doctor"), (3, "doctor"), (4, "patient")]:
            self.db.users.insert_one(dict(id=uid, role=role, name="Demo", place_name="Test", patient_id="p"))
            self.headers[uid] = {"Authorization": "Bearer " + make_token(uid, role)}
        for name, value in {
            "check_quality": lambda data: PASS,
            "model_predict": predict,
            "resolve_place_token": lambda *args: dict(latitude=0, longitude=0, provider="test",
                                                      place_id="01", display_name="Test"),
            "assign_doctor": lambda *a, **kw: (2, "assigned", {"distance_km": 1}),
            "notify_case_received": lambda *a: None,
            "notify_review_completed": lambda *a, **kw: None,
        }.items():
            patcher = patch.object(server, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def submit(self, files=None, **kwargs):
        data = dict(patient_name="Demo", patient_place="Test", patient_age="42", patient_mobile="1234567890",
                    consent="true", capture_mode="both", eyes_confirmed="true")
        data.update(kwargs)
        data = {k: v for k, v in data.items() if v is not None}
        if files is None:
            files = {"right_photo": (RIGHT, "OD.png"), "left_photo": (LEFT, "OS.png")}
        for key, (raw, name) in files.items():
            data[key] = (io.BytesIO(raw), name)
        return self.client.post("/api/hw/submit", data=data, headers=self.headers[1])

    def test_paired_case_review_and_reports(self):
        result = self.submit()
        self.assertEqual(result.status_code, 201, result.data)
        case = result.json
        self.assertEqual((case["primary_eye"], case["ai_grade"], case["urgent"]), ("left", 2, 1))
        self.assertEqual(self.db.cases.count_documents({}), 1)
        self.assertEqual(self.db.fs.files.count_documents({}), 4)
        self.assertEqual(case["eyes"]["right"]["ai_grade"], 1)
        cid = case["id"]
        doc = "/api/doc/cases/" + cid
        public = "/api/public/report/" + self.db.cases.find_one()["public_report_access_token"]
        self.assertEqual(self.client.get(public + "/image?eye=right").status_code, 409)
        for eye, data in [("left", LEFT), ("right", RIGHT)]:
            for kind in ["photo", "heatmap"]:
                url = doc + f"/image?eye={eye}&type={kind}"
                self.assertEqual(self.client.get(url, headers=self.headers[2]).data, data)
                self.assertEqual(self.client.get(url, headers=self.headers[3]).status_code, 404)
        self.assertEqual(self.client.get(doc + "/image?eye=other", headers=self.headers[2]).status_code, 404)

        def review(grades, overall):
            return self.client.post(doc + "/review", headers=self.headers[2],
                                    json=dict(action="review", doctor_grade=overall, eye_grades=grades))
        for invalid in [None, {"left": 2}, {"left": 2, "right": True}, {"left": 2, "right": 3}]:
            self.assertEqual(review(invalid, 2).status_code, 400)
        grades = {"right": 2, "left": 0}
        saved = review(grades, 2)
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.json["eye_grades"], grades)
        self.assertEqual(self.client.get(public).json["eye_grades"], grades)
        self.assertEqual(self.client.get(public + "/image?eye=right").data, RIGHT)
        self.assertEqual(self.client.get(public + "/image?eye=left&type=heatmap").data, LEFT)
        self.assertTrue(self.client.get(public + "/pdf").data.startswith(b"%PDF"))
        self.db.cases.update_one({"id": cid}, {"$set": {"patient_id": "p"}})
        path = "/api/v1/patient/cases/" + cid + "/image?eye=left"
        self.assertEqual(self.client.get(path, headers=self.headers[4]).data, LEFT)
        pdf = self.client.get(doc + "/pdf", headers=self.headers[2])
        self.assertTrue(pdf.data.startswith(b"%PDF"), pdf.data[:200])
        self.assertEqual(review({"right": 2, "left": 1}, 2).status_code, 200)
        self.assertEqual(self.db.care_plans.count_documents({}), 2)

    def test_duplicate_and_mirrored(self):
        for raw in (RIGHT, png("red", mirrored=True)):
            result = self.submit({"right_photo": (RIGHT, "a.png"), "left_photo": (raw, "b.png")})
            self.assertEqual(result.json["code"], "duplicate_eye")
        self.assertEqual(self.db.fs.files.count_documents({}), 0)

    def test_screening_retry_returns_the_original_case(self):
        fields = dict(submission_id="685fcdee-c8cc-4d86-b7bb-eec6c7502b54",
                      screening_patient_id="PHC-001", diabetes_duration="7")
        result = self.submit(**fields)
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.json["screening_patient_id"], "PHC-001")
        self.assertEqual(result.json["diabetes_duration"], 7)
        self.assertNotIn("patient_id", result.json)
        with patch.object(server, "resolve_place_token", side_effect=ValueError("Expired token")):
            replay = self.submit(**fields)
        self.assertEqual(replay.status_code, 200, replay.data)
        self.assertEqual(replay.json["id"], result.json["id"])
        self.assertEqual(self.db.cases.count_documents({}), 1)
        self.assertEqual(self.db.fs.files.count_documents({}), 4)

    def test_labels_and_single_eye(self):
        self.assertEqual(self.submit(eyes_confirmed="false").status_code, 400)
        files = {"left_photo": (LEFT, "patient_OD.png")}
        self.assertEqual(self.submit(files).status_code, 400)
        self.assertEqual(self.submit(files, capture_mode="left").status_code, 400)
        single = dict(capture_mode="left", missing_eye_reason="Unable to capture right eye")
        self.assertEqual(self.submit(files, **single).status_code, 400)
        result = self.submit(files, **single, laterality_override="Checked camera record")
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.json["laterality_conflicts"], ["left"])
        self.assertEqual(list(result.json["eyes"]), ["left"])

    def test_failed_second_eye_never_commits(self):
        with patch.object(server, "check_quality", side_effect=[PASS, dict(PASS, passed=False, issue_codes=["dark"])]):
            result = self.submit()
            self.assertEqual((result.status_code, result.json["eye"]), (422, "left"))
        with patch.object(server, "model_predict", side_effect=[predict(RIGHT), server.ModelUnavailableError("offline")]):
            result = self.submit()
            self.assertEqual((result.status_code, result.json["eye"]), (503, "left"))
        self.assertEqual(self.db.fs.files.count_documents({}), 0)
        self.assertEqual(self.db.cases.count_documents({}), 0)

    def test_partial_gridfs_write_is_removed(self):
        save = server.save_image_to_gridfs

        def fail_left(*args, **kwargs):
            if kwargs["metadata"]["type"] == "left_photo":
                raise RuntimeError("test storage failure")
            return save(*args, **kwargs)

        with patch.object(server, "save_image_to_gridfs", fail_left), self.assertLogs(server.logger, "ERROR"):
            self.assertEqual(self.submit().status_code, 500)
        self.assertEqual(self.db.fs.files.count_documents({}), 0)
        self.assertEqual(self.db.cases.count_documents({}), 0)

    def test_original_and_enhanced_are_bound_to_one_eye(self):
        original = png("purple")
        files = {"right_photo": (RIGHT, "OD.png"), "left_photo": (LEFT, "enhanced.png"),
                 "left_original_photo": (original, "OS.png")}
        with patch.object(server, "check_quality", lambda raw: dict(PASS, passed=False, issue_codes=["dark"])
                          if raw == original else PASS), patch.object(server, "enhance_dark_image",
                          return_value=(LEFT, {"version": "test"})):
            response = self.submit(files, left_image_variant="enhanced")
        self.assertEqual(response.status_code, 201, response.data)
        path = "/api/hw/cases/" + response.json["id"] + "/image?type=original_photo&eye="
        self.assertEqual(self.client.get(path + "left", headers=self.headers[1]).data, original)
        self.assertEqual(self.client.get(path + "right", headers=self.headers[1]).status_code, 404)

    def test_transformed_copies_blocked_before_inference(self):
        folder = Path(__file__).resolve().parents[1] / "docs/audit-assets"
        raw = (folder / "referable-original.png").read_bytes()
        image = Image.open(io.BytesIO(raw)).convert("RGB")
        for modified in (image.resize((384, 384)), image.rotate(12),
                         image.transpose(Image.Transpose.FLIP_LEFT_RIGHT),
                         image.crop((50, 50, image.width - 50, image.height - 50))):
            buf = io.BytesIO()
            modified.save(buf, "JPEG", quality=70)
            with patch.object(server, "model_predict") as model:
                result = self.submit({"right_photo": (raw, "r.png"), "left_photo": (buf.getvalue(), "l.jpg")})
                self.assertEqual(result.json["code"], "duplicate_eye")
                model.assert_not_called()
        self.assertEqual(self.db.cases.count_documents({}), 0)
        other = (folder / "non_referable-original.png").read_bytes()
        self.assertFalse(server.same_capture(raw, other))

    def test_clear_uncertain_eye_is_retained_for_review(self):
        low = dict(predict(RIGHT), grade=0, confidence=.28,
                   class_probabilities=dict(zip("01234", [.28,.26,.22,.14,.10])))
        with patch.object(server, "model_predict", side_effect=[low, predict(LEFT)]):
            result = self.submit()
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.json["uncertain_eyes"], ["right"])
        self.assertTrue(result.json["urgent"])
        self.assertFalse(result.json["severity_priority"])
        scan = result.json["eyes"]["right"]
        self.assertTrue(scan["qc_passed"])
        self.assertEqual(scan["uncertainty"]["reasons"],
                         ["very_low_score", "close_grades", "diffuse_probabilities"])
        self.assertAlmostEqual(scan["uncertainty"]["margin"], .02)
        self.assertTrue(self.db.case_events.find_one({"event_type": "uncertainty_review"}))

    def test_adjustment_cannot_silently_clear_low_raw_score(self):
        flag = server.uncertainty_for(dict(confidence=.85, raw_confidence=.49))
        self.assertEqual(flag["reasons"], ["low_raw_score"])
        self.assertFalse(server.uncertainty_for(predict(LEFT))["flagged"])

    def test_legacy_submission(self):
        result = self.submit({"photo": (RIGHT, "a.png")}, capture_mode=None, eyes_confirmed=None)
        self.assertEqual(result.status_code, 201, result.data)
        self.assertNotIn("eyes", result.json)


if __name__ == "__main__":
    unittest.main()
