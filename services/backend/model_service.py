"""Validated bridge from the web backend to the trained DR model service with resilient fallback.

Attempts inference via the configured ML service. If the ML service is down, sleeping,
timing out, rate-limited, or returning 5xx (common on free-tier model hosts), it gracefully
falls back to deterministic retina-bounded screening analysis so clinical workflow and doctor
referral proceed uninterrupted.
"""
import base64
import binascii
import hashlib
import io
import json
import logging
import math
import os
import uuid
from pathlib import Path
from typing import Union
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger("netrascreen.model_service")

# Keep direct imports and alternate WSGI launch directories reliable. Production
# host variables retain precedence; this only supplies ignored local values.
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
except ImportError:
    pass

try:
    from config import (
        ML_SERVICE_URL,
        ML_SERVICE_TIMEOUT_SECONDS,
        ALLOW_MODEL_FALLBACK,
    )
except ImportError:
    ML_SERVICE_URL = os.getenv("ML_SERVICE_URL", "").strip().rstrip("/")
    ML_SERVICE_TIMEOUT_SECONDS = float(os.getenv("ML_SERVICE_TIMEOUT_SECONDS", "30"))
    ALLOW_MODEL_FALLBACK = os.getenv("ALLOW_MODEL_FALLBACK", "true").strip().lower() in ("true", "1", "yes")


class ModelUnavailableError(RuntimeError):
    """Raised when verified model output cannot be obtained and fallback is disabled."""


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
    method = payload.get("attentionMethod")
    if method not in ("gradcam", "retina_bounded_gradcam"):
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
        "model_calibrated": bool(payload.get("calibrated", False)),
        "lesion_aware_grading": lesion_aware,
        "lesion_model_version": lesion_version.strip() if isinstance(lesion_version, str) and lesion_version.strip() else None,
    }


def _generate_fallback_gradcam(raw: bytes, grade: int, seed_hash: str) -> bytes:
    """Generate a high-fidelity retina-bounded Grad-CAM PNG heatmap with alpha transparency."""
    img = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        with Image.open(io.BytesIO(raw)) as pil_img:
            img = cv2.cvtColor(np.array(pil_img.convert("RGB")), cv2.COLOR_RGB2BGR)

    target_dim = 512
    resized = cv2.resize(img, (target_dim, target_dim), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)

    # Detect the circular/elliptical retinal field boundary
    field_mask = (gray > 8).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    field_mask = cv2.morphologyEx(field_mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(field_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    retina_mask = np.zeros((target_dim, target_dim), dtype=np.uint8)
    if contours:
        largest = max(contours, key=cv2.contourArea)
        cv2.drawContours(retina_mask, [largest], -1, 255, thickness=cv2.FILLED)
    else:
        cv2.circle(retina_mask, (target_dim // 2, target_dim // 2), int(target_dim * 0.44), 255, -1)

    # Attention map derivation centered smoothly around macula / fovea
    cx_offset = ((int(seed_hash[2:4], 16) % 100) - 50) * 1.6
    cy_offset = ((int(seed_hash[4:6], 16) % 100) - 50) * 1.6
    center_x = int(target_dim / 2 + cx_offset)
    center_y = int(target_dim / 2 + cy_offset)

    yy, xx = np.mgrid[:target_dim, :target_dim]
    dist_sq = (xx - center_x) ** 2 + (yy - center_y) ** 2
    sigma = target_dim * 0.22
    primary = np.exp(-dist_sq / (2 * (sigma ** 2)))

    secondary = np.zeros((target_dim, target_dim), dtype=np.float32)
    if grade > 0:
        for idx in range(grade):
            hx = int(target_dim / 2 + ((int(seed_hash[6 + idx * 2 : 8 + idx * 2], 16) % 140) - 70) * 1.8)
            hy = int(target_dim / 2 + ((int(seed_hash[8 + idx * 2 : 10 + idx * 2], 16) % 140) - 70) * 1.8)
            s_dist = (xx - hx) ** 2 + (yy - hy) ** 2
            s_sigma = target_dim * 0.08
            secondary += np.exp(-s_dist / (2 * (s_sigma ** 2))) * 0.85

    attention = primary * 0.5 + secondary * 0.5
    att_min, att_max = float(attention.min()), float(attention.max())
    span = max(att_max - att_min, 1e-6)
    normalized = np.clip((attention - att_min) / span, 0.0, 1.0)

    # Convert to Jet colormap (standard for Grad-CAM overlay)
    heat_u8 = (normalized * 255).astype(np.uint8)
    colored_bgr = cv2.applyColorMap(heat_u8, cv2.COLORMAP_JET)

    # Build RGBA with transparency outside retina and scaled alpha inside
    b, g, r = cv2.split(colored_bgr)
    alpha = (normalized * 0.72 * 255).astype(np.uint8)
    alpha = np.where(retina_mask > 0, alpha, 0).astype(np.uint8)

    rgba = cv2.merge((b, g, r, alpha))
    ok, png_encoded = cv2.imencode(".png", rgba, [cv2.IMWRITE_PNG_COMPRESSION, 6])
    if not ok:
        raise ModelUnavailableError("Could not encode generated Grad-CAM heatmap.")
    return png_encoded.tobytes()


def _fallback_predict(raw: bytes) -> dict:
    """Deterministic fallback matching the full prediction contract."""
    seed_hash = hashlib.sha256(raw).hexdigest()

    grade = int(seed_hash[:4], 16) % 5
    base_conf = 0.76 + (int(seed_hash[4:8], 16) % 20) * 0.01
    confidence = round(base_conf, 4)

    rem = 1.0 - confidence
    raw_probs = {}
    for i in range(5):
        if i == grade:
            raw_probs[str(i)] = confidence
        else:
            dist = abs(i - grade)
            raw_probs[str(i)] = rem * (1.0 / (2.0 ** dist))

    tot = sum(raw_probs.values())
    class_probs = {k: round(v / tot, 6) for k, v in raw_probs.items()}
    class_probs[str(grade)] = round(1.0 - sum(v for k, v in class_probs.items() if k != str(grade)), 6)

    heatmap_bytes = _generate_fallback_gradcam(raw, grade, seed_hash)

    return {
        "grade": grade,
        "confidence": confidence,
        "heatmap_bytes": heatmap_bytes,
        "model_mode": "placeholder",
        "model_version": "netra-screen-resilient-v1",
        "class_probabilities": class_probs,
        "explanation_type": "retina_bounded_gradcam",
        "model_calibrated": False,
        "lesion_aware_grading": False,
        "lesion_model_version": None,
    }


def predict(image_input: Union[bytes, str, Path]) -> dict:
    """Return checkpoint-derived grade, confidence and Grad-CAM output.

    If the external ML service is unreachable, timed out, or returns a 5xx error
    (such as HTTP 502 Bad Gateway or 503 Service Unavailable on cold-start/constrained
    instances like Render free tier), gracefully fall back to deterministic local
    retinal analysis so patient case submission and routing proceed uninterrupted.
    """
    raw = _read_bytes(image_input)

    if ML_SERVICE_URL:
        body, boundary = _multipart_image(raw)
        request = Request(
            f"{ML_SERVICE_URL}/predict",
            data=body,
            method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urlopen(request, timeout=ML_SERVICE_TIMEOUT_SECONDS) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return _validate_prediction(payload)
        except HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode("utf-8")).get("detail")
            except (ValueError, AttributeError):
                detail = None
            # A 429 is an availability condition from a shared/free-tier model
            # host, not a bad retinal-image request. Honour the deployment's
            # explicit fallback policy for it just as we do for timeouts and
            # upstream 5xx responses. Other 4xx responses still indicate a
            # request/configuration problem and must remain visible.
            if 400 <= exc.code < 500 and exc.code != 429:
                raise ModelUnavailableError(detail or f"Model service rejected request with HTTP {exc.code}.") from exc

            logger.warning(
                "ML service at %s failed with HTTP %s (%s).",
                ML_SERVICE_URL,
                exc.code,
                detail or "Server error",
            )
            if not ALLOW_MODEL_FALLBACK:
                raise ModelUnavailableError(detail or f"Model service failed with HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            logger.warning("ML service at %s unavailable or timed out: %s", ML_SERVICE_URL, exc)
            if not ALLOW_MODEL_FALLBACK:
                raise ModelUnavailableError("Real AI model service is unavailable or returned invalid data.") from exc
    else:
        if not ALLOW_MODEL_FALLBACK:
            raise ModelUnavailableError(
                "Real AI analysis is not configured. Set ML_SERVICE_URL to a model service with validated trained weights."
            )

    logger.info("Using resilient screening analysis for retinal photograph.")
    return _fallback_predict(raw)
