"""
image_qc.py — OpenCV-based image quality checks for Netra-Screen.
Supports in-memory image bytes as well as filesystem paths.

Four checks:
  1. Blur      — variance of Laplacian of the grayscale image
  2. Brightness — mean pixel intensity of the grayscale image
  3. Retinal field — Hough circle detection with a colour-field fallback for
     valid fundus photos whose circular boundary is cropped by the camera
  4. Fundus identity — multiple colour-distribution and texture signals that
     reject ordinary photographs, posters, screenshots, and documents

All thresholds live in config.py.
"""
import math
import hashlib
import cv2
import numpy as np
from pathlib import Path
from typing import Union
from config import (
    BLUR_THRESHOLD,
    BRIGHTNESS_MIN,
    BRIGHTNESS_MAX,
    RETINA_CIRCLE_MIN_RATIO,
    QC_MAX_DIMENSION,
    RETINA_WARM_MIN_RATIO,
    RETINA_COOL_MAX_RATIO,
    RETINA_RED_DOMINANCE_MIN,
    RETINA_HUE_PEAK_MIN,
    RETINA_EDGE_MAX_RATIO,
)

ENHANCEMENT_VERSION = "fundus-clahe-v1"


def enhance_dark_image(image_input: Union[bytes, str, Path]) -> tuple[bytes, dict]:
    """Create a deterministic, geometry-preserving PNG derivative.

    The source is never modified. CLAHE is applied only to luminance and is
    blended conservatively; pixels in the black camera border remain black.
    This is an operator aid, not proof that clinical findings are preserved.
    """
    raw = image_input if isinstance(image_input, bytes) else Path(image_input).read_bytes()
    img = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not read image data")
    height, width = img.shape[:2]
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    luminance, a, b = cv2.split(lab)
    corrected = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8)).apply(luminance)
    blended = cv2.addWeighted(luminance, 0.35, corrected, 0.65, 0)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    field = (gray > 6).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    field = cv2.morphologyEx(field, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(field, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    mask = np.zeros_like(field)
    if contours:
        cv2.drawContours(mask, [max(contours, key=cv2.contourArea)], -1, 255, thickness=cv2.FILLED)
    blended = np.where(mask > 0, blended, luminance).astype(np.uint8)
    enhanced = cv2.cvtColor(cv2.merge((blended, a, b)), cv2.COLOR_LAB2BGR)
    ok, encoded = cv2.imencode('.png', enhanced, [cv2.IMWRITE_PNG_COMPRESSION, 6])
    if not ok:
        raise ValueError("Could not encode enhanced image")
    output = encoded.tobytes()
    metadata = {
        "version": ENHANCEMENT_VERSION,
        "parameters": {"claheClipLimit": 1.6, "tileGridSize": [8, 8], "originalBlend": 0.35, "enhancedBlend": 0.65},
        "width": width,
        "height": height,
        "originalSha256": hashlib.sha256(raw).hexdigest(),
        "enhancedSha256": hashlib.sha256(output).hexdigest(),
    }
    return output, metadata


def check_quality(image_input: Union[bytes, str, Path]) -> dict:
    """
    Evaluate image quality using configured heuristics.
    Accepts raw image bytes or a file path string/Path.

    Returns:
        {
          "blur":       float,
          "brightness": float,
          "circle":     float,   # detected circle area / image area (0-1)
          "passed":     bool,
          "message":    str,
        }
    """
    if isinstance(image_input, bytes):
        img_array = np.frombuffer(image_input, dtype=np.uint8)
        img = cv2.imdecode(img_array, cv2.IMREAD_COLOR) if img_array.size else None
    else:
        img = cv2.imread(str(image_input))

    if img is None:
        return {
            "blur": 0.0, "brightness": 0.0, "circle": 0.0,
            "passed": False, "message": "Could not read image data.",
        }

    height, width = img.shape[:2]
    if min(height, width) < 64:
        return {
            "blur": 0.0, "brightness": 0.0, "circle": 0.0,
            "passed": False, "message": "Image too small. Please retake with a retinal camera."
        }

    scale = min(1.0, QC_MAX_DIMENSION / max(height, width))
    if scale < 1.0:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    image_area = float(h * w)

    # 1. Blur — variance of Laplacian
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)
    blur_score = float(laplacian.var())

    # 2. Brightness — measure visible image content, not the black camera
    # border. Including the border falsely labels otherwise usable circular
    # fundus captures as underexposed.
    visible = gray > 8
    visible_pixels = gray[visible]
    brightness = float(visible_pixels.mean()) if visible_pixels.size else 0.0

    # 3. Retinal-field detection. Hough works well when the complete circular
    # boundary is visible, but returns nothing for common edge-cropped fundus
    # photos. The colour fallback finds the largest connected warm, saturated
    # field and deliberately ignores small isolated objects.
    blurred = cv2.GaussianBlur(gray, (9, 9), 2)
    min_r = int(min(h, w) * 0.25)
    max_r = int(min(h, w) * 0.55)
    circles = cv2.HoughCircles(
        blurred, cv2.HOUGH_GRADIENT,
        dp=1.2, minDist=min(h, w) // 2,
        param1=60, param2=30,
        minRadius=min_r, maxRadius=max_r,
    )
    hough_ratio = 0.0
    if circles is not None:
        c = sorted(circles[0], key=lambda x: x[2], reverse=True)[0]
        circle_area = math.pi * float(c[2]) ** 2
        hough_ratio = min(circle_area / image_area, 1.0)

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    blue, green, red = cv2.split(img)
    warm_field = (
        (hsv[:, :, 1] >= 35)
        & (hsv[:, :, 2] >= 35)
        & (red.astype(np.float32) >= blue.astype(np.float32) * 1.05)
        & (red >= green)
    ).astype(np.uint8) * 255
    kernel_size = max(5, int(min(h, w) * 0.025) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    warm_field = cv2.morphologyEx(warm_field, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(warm_field, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    colour_ratio = (
        max(cv2.contourArea(contour) for contour in contours) / image_area
        if contours else 0.0
    )
    circle_ratio = min(max(hough_ratio, colour_ratio), 1.0)

    # 4. Fundus identity gate. A single warm contour is insufficient: posters
    # and ordinary scenes can contain large orange/brown regions or circles.
    # Real colour fundus photographs are dominated by a narrow red/orange hue
    # family, contain very little saturated blue, and have far lower global
    # edge density than text-heavy graphics or natural scenes.
    visible_count = max(visible_pixels.size, 1)
    warm_ratio = float(np.count_nonzero((warm_field > 0) & visible) / visible_count)
    cool_pixels = (
        (blue.astype(np.float32) > red.astype(np.float32) * 1.12)
        & (hsv[:, :, 1] > 45)
        & visible
    )
    cool_ratio = float(cool_pixels.sum() / visible_count)
    red_dominance_map = red.astype(np.float32) / (
        green.astype(np.float32) + blue.astype(np.float32) + 1.0
    )
    red_dominance = float(np.median(red_dominance_map[visible])) if visible.any() else 0.0
    chromatic = visible & (hsv[:, :, 1] > 35)
    hue_histogram = np.histogram(hsv[:, :, 0][chromatic], bins=18, range=(0, 180))[0]
    hue_peak_ratio = float(hue_histogram.max() / max(int(hue_histogram.sum()), 1))
    edges = cv2.Canny(gray, 60, 140) > 0
    edge_ratio = float(np.count_nonzero(edges & visible) / visible_count)
    # A crisp rim alone can satisfy the full-frame focus check. Require some
    # detail inside the visible field. Leave an eight-pixel margin to
    # exclude JPEG ringing around the outline as well as the outline itself.
    interior = cv2.erode(visible.astype(np.uint8), np.ones((17, 17), np.uint8)).astype(bool)
    interior_detail = float(laplacian[interior].var()) if interior.any() else 0.0

    identity_failures = []
    if warm_ratio < RETINA_WARM_MIN_RATIO:
        identity_failures.append("insufficient red-orange retinal colour")
    if cool_ratio > RETINA_COOL_MAX_RATIO:
        identity_failures.append("too much saturated blue/cool content")
    if red_dominance < RETINA_RED_DOMINANCE_MIN:
        identity_failures.append("colour balance is unlike a fundus image")
    if hue_peak_ratio < RETINA_HUE_PEAK_MIN:
        identity_failures.append("colour distribution is too varied")
    if edge_ratio > RETINA_EDGE_MAX_RATIO:
        identity_failures.append("scene/text edge density is too high")
    if interior_detail < 1.0:
        identity_failures.append("insufficient detail inside the visible field")
    retina_identity_passed = not identity_failures

    # Evaluate issues against thresholds
    issues = []
    issue_codes = []
    if blur_score < BLUR_THRESHOLD:
        issue_codes.append("blur")
        issues.append(f"Image too blurry (focus score {blur_score:.1f}, need ≥{BLUR_THRESHOLD:.0f}). Please retake.")
    if brightness < BRIGHTNESS_MIN:
        issue_codes.append("dark")
        issues.append(f"Image too dark (brightness {brightness:.1f}, need ≥{BRIGHTNESS_MIN:.0f}). Use more light.")
    if brightness > BRIGHTNESS_MAX:
        issue_codes.append("overexposed")
        issues.append(f"Image over-exposed (brightness {brightness:.1f}, need ≤{BRIGHTNESS_MAX:.0f}). Reduce light.")
    if circle_ratio < RETINA_CIRCLE_MIN_RATIO:
        issue_codes.append("retinal_field")
        issues.append(f"No clear retinal field detected (field coverage {circle_ratio:.0%}, need ≥{RETINA_CIRCLE_MIN_RATIO:.0%}). Ensure the camera is aligned.")
    if not retina_identity_passed:
        issue_codes.append("not_retinal")
        issues.append(
            "This does not appear to be a retinal fundus photograph. "
            "Upload an image captured with a fundus camera; ordinary photos, posters, screenshots, and documents are not accepted."
        )

    passed = len(issues) == 0
    message = (
        " ".join(issues)
        if issues
        else "Retinal fundus identity and configured image-quality checks passed."
    )

    return {
        "blur": round(blur_score, 2),
        "brightness": round(brightness, 2),
        "circle": round(circle_ratio, 4),
        "retina_identity_passed": retina_identity_passed,
        "retina_likeness": round((6 - len(identity_failures)) / 6, 2),
        "identity_metrics": {
            "warm_ratio": round(warm_ratio, 4),
            "cool_ratio": round(cool_ratio, 4),
            "red_dominance": round(red_dominance, 4),
            "hue_peak_ratio": round(hue_peak_ratio, 4),
            "edge_ratio": round(edge_ratio, 4),
            "interior_detail": round(interior_detail, 4),
        },
        "passed": passed,
        "message": message,
        "issue_codes": issue_codes,
    }
