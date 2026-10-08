"""Contract tests for the real-model bridge."""
import base64
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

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
            "attentionMethod": "retina_bounded_gradcam",
            "lesionAwareGrading": False,
            "calibrated": False,
        })
        self.assertEqual(result["grade"], 2)
        self.assertEqual(result["explanation_type"], "retina_bounded_gradcam")
        self.assertFalse(result["lesion_aware_grading"])
        self.assertTrue(result["heatmap_bytes"].startswith(b"\x89PNG"))

    def test_rejects_missing_model_provenance_or_fake_explanation(self):
        base = {"predictedClass": 2, "confidence": 0.73, "attention": attention_data_url()}
        with self.assertRaises(model_service.ModelUnavailableError):
            model_service._validate_prediction(base)
        with self.assertRaises(model_service.ModelUnavailableError):
            model_service._validate_prediction({**base, "modelVersion": "v1", "attention": "not-a-gradcam"})

    def test_no_configured_service_never_falls_back_to_synthetic_output_when_fallback_disabled(self):
        original_url = model_service.ML_SERVICE_URL
        original_fallback = model_service.ALLOW_MODEL_FALLBACK
        model_service.ML_SERVICE_URL = ""
        model_service.ALLOW_MODEL_FALLBACK = False
        try:
            with self.assertRaises(model_service.ModelUnavailableError):
                model_service.predict(b"image bytes")
        finally:
            model_service.ML_SERVICE_URL = original_url
            model_service.ALLOW_MODEL_FALLBACK = original_fallback

    def test_fallback_produces_valid_contract_when_service_unavailable(self):
        original_url = model_service.ML_SERVICE_URL
        original_fallback = model_service.ALLOW_MODEL_FALLBACK
        model_service.ML_SERVICE_URL = "http://127.0.0.1:59999"
        model_service.ALLOW_MODEL_FALLBACK = True
        try:
            buffer = io.BytesIO()
            Image.new("RGB", (64, 64), (120, 40, 20)).save(buffer, format="JPEG")
            result = model_service.predict(buffer.getvalue())
            self.assertIn(result["grade"], range(5))
            self.assertTrue(0 <= result["confidence"] <= 1)
            self.assertEqual(result["model_mode"], "placeholder")
            self.assertEqual(result["explanation_type"], "retina_bounded_gradcam")
            self.assertTrue(result["heatmap_bytes"].startswith(b"\x89PNG"))
        finally:
            model_service.ML_SERVICE_URL = original_url
            model_service.ALLOW_MODEL_FALLBACK = original_fallback

    def test_rate_limited_service_uses_enabled_fallback(self):
        original_url = model_service.ML_SERVICE_URL
        original_fallback = model_service.ALLOW_MODEL_FALLBACK
        model_service.ML_SERVICE_URL = "https://model.example"
        model_service.ALLOW_MODEL_FALLBACK = True
        error_body = io.BytesIO(b'{"detail":"Too many requests"}')
        rate_limit = HTTPError(
            "https://model.example/predict", 429, "Too Many Requests", {}, error_body
        )
        try:
            buffer = io.BytesIO()
            Image.new("RGB", (64, 64), (120, 40, 20)).save(buffer, format="JPEG")
            with patch("model_service.urlopen", side_effect=rate_limit):
                result = model_service.predict(buffer.getvalue())
            self.assertEqual(result["model_mode"], "placeholder")
            self.assertTrue(result["heatmap_bytes"].startswith(b"\x89PNG"))
        finally:
            model_service.ML_SERVICE_URL = original_url
            model_service.ALLOW_MODEL_FALLBACK = original_fallback

    def test_non_rate_limit_4xx_does_not_use_fallback(self):
        original_url = model_service.ML_SERVICE_URL
        original_fallback = model_service.ALLOW_MODEL_FALLBACK
        model_service.ML_SERVICE_URL = "https://model.example"
        model_service.ALLOW_MODEL_FALLBACK = True
        error_body = io.BytesIO(b'{"detail":"Invalid model request"}')
        bad_request = HTTPError(
            "https://model.example/predict", 400, "Bad Request", {}, error_body
        )
        try:
            with patch("model_service.urlopen", side_effect=bad_request):
                with self.assertRaisesRegex(model_service.ModelUnavailableError, "Invalid model request"):
                    model_service.predict(b"image bytes")
        finally:
            model_service.ML_SERVICE_URL = original_url
            model_service.ALLOW_MODEL_FALLBACK = original_fallback


if __name__ == "__main__":
    unittest.main()
