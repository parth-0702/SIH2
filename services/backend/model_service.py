"""Validated bridge from the web backend to the trained DR model service.

Synthetic grades and heatmaps are intentionally not generated here. The ML
service must return a prediction from a loaded checkpoint and a PNG Grad-CAM.
"""
import base64
import binascii
import io
import json
import math
import os
import re
import uuid
from pathlib import Path
from typing import Union
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image, UnidentifiedImageError

# Keep direct imports and alternate WSGI launch directories reliable. Production
# host variables retain precedence; this only supplies ignored local values.
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
except ImportError:
    pass

ML_SERVICE_URL = os.getenv("ML_SERVICE_URL", "").strip().rstrip("/")
ML_SERVICE_TIMEOUT_SECONDS = float(os.getenv("ML_SERVICE_TIMEOUT_SECONDS", "90"))


class ImageQualityError(ValueError):
    """The ML image-quality gate explicitly rejected a photograph."""


class ModelUnavailableError(RuntimeError):
    """Raised when verified model output cannot be obtained."""


def _read_bytes(image_input: Union[bytes, str, Path]) -> bytes:
    return image_input if isinstance(image_input, bytes) else Path(image_input).read_bytes()


def _multipart_image(raw: bytes) -> tuple[bytes, str]:
    boundary = f"----NetraScreen{uuid.uuid4().hex}"
    mime = "image/png" if raw.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg"
    extension = "png" if mime == "image/png" else "jpg"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="retina.{extension}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode("ascii") + raw + f"\r\n--{boundary}--\r\n".encode("ascii")
    return body, boundary


def _decode_gradcam(value: object) -> bytes:
    if not isinstance(value, str) or not value.startswith("data:image/png;base64,"):
        raise ModelUnavailableError("Model service did not return a PNG Grad-CAM explanation.")
    try:
        result = base64.b64decode(value.split(",", 1)[1], validate=True)
        with Image.open(io.BytesIO(result)) as image:
            if image.format != "PNG" or image.width < 16 or image.height < 16:
                raise ModelUnavailableError("Model service returned an invalid Grad-CAM image.")
            image.verify()
        return result
    except (binascii.Error, UnidentifiedImageError, OSError) as exc:
        raise ModelUnavailableError("Model service returned an invalid Grad-CAM image.") from exc


def _validate_prediction(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise ModelUnavailableError("Model service returned an invalid response.")
    grade = payload.get("predictedClass")
    confidence = payload.get("confidence")
    if isinstance(grade, bool) or not isinstance(grade, int) or not 0 <= grade <= 4:
        raise ModelUnavailableError("Model service returned an invalid DR grade.")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise ModelUnavailableError("Model service returned an invalid confidence value.")
    confidence = float(confidence)
    if not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise ModelUnavailableError("Model service returned an invalid confidence value.")
    version = payload.get("modelVersion")
    if not isinstance(version, str) or not version.strip():
        raise ModelUnavailableError("Model service did not report its checkpoint version.")
    probabilities = payload.get("classProbabilities")
    if not isinstance(probabilities, dict) or set(probabilities) != {str(i) for i in range(5)}:
        raise ModelUnavailableError("Model service did not return all five class probabilities.")
    probability_values = {}
    for key, value in probabilities.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ModelUnavailableError("Model service returned invalid class probabilities.")
        probability_values[key] = float(value)
    if not math.isclose(sum(probability_values.values()), 1.0, rel_tol=1e-5, abs_tol=1e-5):
        raise ModelUnavailableError("Model service returned unnormalised class probabilities.")
    if (not math.isclose(confidence, probability_values[str(grade)], abs_tol=1e-6)
            or confidence + 1e-6 < max(probability_values.values())):
        raise ModelUnavailableError("Grade and probability distribution disagree.")
    calibrated = payload.get("calibrated", False)
    profile = payload.get("calibration")
    raw = payload.get("rawConfidence", confidence)
    if (type(calibrated) is not bool or type(raw) not in (int, float) or not 0 <= raw <= 1):
        raise ModelUnavailableError("Invalid calibration status or raw confidence.")
    if calibrated:
        if (not isinstance(profile, dict) or profile.get("method") != "temperature-v1"
                or profile.get("dataset") != "IDRiD"
                or not isinstance(profile.get("id"), str) or len(profile["id"]) != 64
                or version != "efficientnet-b4:" + str(payload.get("checkpointSha256"))
                or type(profile.get("temperature")) not in (int, float)
                or not .25 <= profile["temperature"] <= 10 or "rawConfidence" not in payload):
            raise ModelUnavailableError("Missing or incompatible calibration provenance.")
        unscaled = [v ** profile["temperature"] for v in probability_values.values()]
        if not math.isclose(max(unscaled) / sum(unscaled), raw, abs_tol=1e-5):
            raise ModelUnavailableError("Raw and calibrated probabilities disagree.")
    elif profile is not None or raw != confidence:
        raise ModelUnavailableError("Unexpected scaling on raw prediction.")
    method = payload.get("attentionMethod")
    if method not in ("gradcam", "retina_bounded_gradcam", "retina_bounded_gradcam_v2"):
        raise ModelUnavailableError("Model service returned an unsupported explanation type.")
    lesion_aware = payload.get("lesionAwareGrading") is True
    lesion_version = payload.get("lesionModelVersion")
    if lesion_aware and (not isinstance(lesion_version, str) or not lesion_version.strip()):
        raise ModelUnavailableError("Lesion-aware grading requires a versioned lesion model.")
    return {
        "grade": grade,
        "confidence": confidence,
        "heatmap_bytes": _decode_gradcam(payload.get("attention")),
        "model_mode": "trained",
        "model_version": version.strip(),
        "class_probabilities": probability_values,
        "explanation_type": method,
        "model_calibrated": calibrated, "raw_confidence": raw, "calibration": profile,
        "lesion_aware_grading": lesion_aware,
        "lesion_model_version": lesion_version.strip() if isinstance(lesion_version, str) and lesion_version.strip() else None,
    }


def predict(image_input: Union[bytes, str, Path]) -> dict:
    """Return only checkpoint-derived grade, confidence and Grad-CAM output."""
    if not ML_SERVICE_URL:
        raise ModelUnavailableError(
            "Real AI analysis is not configured. Set ML_SERVICE_URL to a model service with validated trained weights."
        )
    raw = _read_bytes(image_input)
    body, boundary = _multipart_image(raw)
    request = Request(
        f"{ML_SERVICE_URL}/predict",
        data=body,
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    if re.fullmatch(r"https://[a-zA-Z0-9-]+\.hf\.space", ML_SERVICE_URL):
        token = os.getenv("ML_HF_TOKEN", "").strip()
        if not token:
            raise ModelUnavailableError("Set ML_HF_TOKEN for the private Hugging Face Space.")
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    try:
        with urlopen(request, timeout=ML_SERVICE_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("detail")
        except (ValueError, AttributeError):
            detail = None
        if exc.code == 422 and isinstance(detail, dict) and detail.get("code") == "not_retinal_or_ungradable":
            raise ImageQualityError(detail.get("message") or "Retake the fundus photograph.") from exc
        raise ModelUnavailableError(detail or f"Model service failed with HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise ModelUnavailableError("Real AI model service is unavailable or returned invalid data.") from exc
    return _validate_prediction(payload)
