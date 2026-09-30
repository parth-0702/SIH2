"""
image_qc.py — OpenCV-based image quality checks for Netra-Screen.
Supports in-memory image bytes as well as filesystem paths.

Three checks:
  1. Blur      — variance of Laplacian of the grayscale image
  2. Brightness — mean pixel intensity of the grayscale image
  3. Retinal field — Hough circle detection with a colour-field fallback for
     valid fundus photos whose circular boundary is cropped by the camera

All thresholds live in config.py.
"""
import math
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
)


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
        img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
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
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    # 2. Brightness — mean intensity
    brightness = float(gray.mean())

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

    # Evaluate issues against thresholds
    issues = []
    if blur_score < BLUR_THRESHOLD:
        issues.append(f"Image too blurry (focus score {blur_score:.1f}, need ≥{BLUR_THRESHOLD:.0f}). Please retake.")
    if brightness < BRIGHTNESS_MIN:
        issues.append(f"Image too dark (brightness {brightness:.1f}, need ≥{BRIGHTNESS_MIN:.0f}). Use more light.")
    if brightness > BRIGHTNESS_MAX:
        issues.append(f"Image over-exposed (brightness {brightness:.1f}, need ≤{BRIGHTNESS_MAX:.0f}). Reduce light.")
    if circle_ratio < RETINA_CIRCLE_MIN_RATIO:
        issues.append(f"No clear retinal field detected (field coverage {circle_ratio:.0%}, need ≥{RETINA_CIRCLE_MIN_RATIO:.0%}). Ensure the camera is aligned.")

    passed = len(issues) == 0
    message = (
        " ".join(issues)
        if issues
        else "Configured image heuristics passed; retinal identity and clinical gradeability are not verified."
    )

    return {
        "blur": round(blur_score, 2),
        "brightness": round(brightness, 2),
        "circle": round(circle_ratio, 4),
        "passed": passed,
        "message": message,
    }
