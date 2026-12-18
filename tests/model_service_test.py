"""Contract tests for the real-model bridge."""
import base64
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

import model_service


def attention_data_url() -> str:
    buffer = io.BytesIO()
    Image.new("RGBA", (32, 32), (255, 80, 0, 120)).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


class ModelServiceTest(unittest.TestCase):
    def test_validates_checkpoint_prediction_and_gradcam(self):
        result = model_service._validate_prediction({
            "predictedClass": 2,
            "confidence": 0.73,
            "attention": attention_data_url(),
            "modelVersion": "efficientnet-b4:abc123",
            "classProbabilities": {"0": 0.05, "1": 0.07, "2": 0.73, "3": 0.10, "4": 0.05},
            "attentionMethod": "retina_bounded_gradcam_v2",
            "lesionAwareGrading": False,
            "calibrated": False,
        })
        self.assertEqual(result["grade"], 2)
        self.assertEqual(result["explanation_type"], "retina_bounded_gradcam_v2")
        self.assertFalse(result["lesion_aware_grading"])
        self.assertTrue(result["heatmap_bytes"].startswith(b"\x89PNG"))

    def test_temperature_scaling_contract(self):
        values = [.45, .25, .15, .10, .05]
        raw = max(values) ** 2 / sum(v ** 2 for v in values)
        payload = dict(predictedClass=0, confidence=.45, rawConfidence=raw,
                       classProbabilities=dict(zip("01234", values)), attention=attention_data_url(),
                       attentionMethod="gradcam", modelVersion="efficientnet-b4:abc", checkpointSha256="abc",
                       calibrated=True, calibration=dict(dataset="IDRiD", temperature=2, id="a"*64,
                                                          method="temperature-v1"))
        self.assertTrue(model_service._validate_prediction(payload)["model_calibrated"])
        for invalid in [dict(calibrated="false"), dict(rawConfidence=.94), dict(calibration=None),
                        dict(confidence=.99), dict(predictedClass=3)]:
            with self.assertRaises(model_service.ModelUnavailableError):
                model_service._validate_prediction({**payload, **invalid})

    def test_rejects_missing_model_provenance_or_fake_explanation(self):
        base = {"predictedClass": 2, "confidence": 0.73, "attention": attention_data_url()}
        with self.assertRaises(model_service.ModelUnavailableError):
            model_service._validate_prediction(base)
        with self.assertRaises(model_service.ModelUnavailableError):
            model_service._validate_prediction({**base, "modelVersion": "v1", "attention": "not-a-gradcam"})

    def test_no_configured_service_never_falls_back_to_synthetic_output(self):
        original = model_service.ML_SERVICE_URL
        model_service.ML_SERVICE_URL = ""
        try:
            with self.assertRaises(model_service.ModelUnavailableError):
                model_service.predict(b"image bytes")
        finally:
            model_service.ML_SERVICE_URL = original

    def test_unavailable_service_never_falls_back_to_synthetic_output(self):
        original = model_service.ML_SERVICE_URL
        model_service.ML_SERVICE_URL = "https://model.example"
        try:
            with patch("model_service.urlopen", side_effect=URLError("offline")):
                with self.assertRaisesRegex(model_service.ModelUnavailableError, "unavailable"):
                    model_service.predict(b"image bytes")
        finally:
            model_service.ML_SERVICE_URL = original

    def test_http_error_never_falls_back_to_synthetic_output(self):
        original = model_service.ML_SERVICE_URL
        model_service.ML_SERVICE_URL = "https://model.example"
        error = HTTPError(
            "https://model.example/predict",
            503,
            "Service Unavailable",
            {},
            io.BytesIO(b'{"detail":"Model is starting"}'),
        )
        try:
            with patch("model_service.urlopen", side_effect=error):
                with self.assertRaisesRegex(model_service.ModelUnavailableError, "Model is starting"):
                    model_service.predict(b"image bytes")
        finally:
            model_service.ML_SERVICE_URL = original


if __name__ == "__main__":
    unittest.main()
