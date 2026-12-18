"""Regression tests for retinal image quality heuristics."""
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

from image_qc import check_quality, enhance_dark_image, ENHANCEMENT_VERSION


def encode(image: np.ndarray) -> bytes:
    ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    assert ok
    return data.tobytes()


class ImageQualityTest(unittest.TestCase):
    def test_edge_cropped_fundus_field_is_accepted(self):
        """A visible retinal field must not require a complete Hough circle."""
        image = np.zeros((512, 768, 3), dtype=np.uint8)
        # The true radius is deliberately outside the Hough search range, as it
        # is when only part of a close/cropped fundus field is visible.
        cv2.circle(image, (800, 256), 500, (28, 105, 185), -1)
        rng = np.random.default_rng(7)
        mask = image[:, :, 2] > 0
        texture = rng.normal(0, 8, image.shape[:2])
        for channel in range(3):
            image[:, :, channel][mask] = np.clip(
                image[:, :, channel][mask] + texture[mask], 0, 255
            )
        # Add low-contrast vessel-like details without making it artificially sharp.
        for y in (190, 255, 320):
            cv2.line(image, (390, y), (760, y + 35), (20, 75, 125), 3)
        image = cv2.GaussianBlur(image, (3, 3), 0)

        result = check_quality(encode(image))

        self.assertGreaterEqual(result["circle"], 0.20, result)
        self.assertTrue(result["passed"], result)

    def test_blank_images_remain_blocked(self):
        for intensity in (0, 128, 255):
            image = np.full((512, 512, 3), intensity, dtype=np.uint8)
            result = check_quality(encode(image))
            self.assertFalse(result["passed"], result)

    def test_sharp_outline_cannot_substitute_for_detail_inside_field(self):
        image = np.zeros((768, 768, 3), dtype=np.uint8)
        cv2.circle(image, (384, 384), 330, (25, 90, 175), -1)

        result = check_quality(encode(image))

        self.assertIn("not_retinal", result["issue_codes"], result)
        self.assertFalse(result["passed"], result)

    def test_black_padding_does_not_dilute_edges(self):
        image = np.zeros((768, 768, 3), dtype=np.uint8)
        image[184:584, 184:584] = (10, 40, 100)
        for x in range(184, 584, 8):
            image[184:584, x:x + 4] = (24, 96, 240)

        result = check_quality(encode(image))

        self.assertGreater(result["identity_metrics"]["edge_ratio"], 0.14, result)
        self.assertIn("not_retinal", result["issue_codes"], result)

    def test_empty_upload_returns_unreadable_result(self):
        result = check_quality(b"")

        self.assertFalse(result["passed"], result)
        self.assertEqual(result["message"], "Could not read image data.")

    def test_colourful_poster_is_rejected_as_non_retinal(self):
        """A sharp, warm, circular-looking graphic must never reach inference."""
        image = np.full((768, 768, 3), (35, 75, 145), dtype=np.uint8)
        cv2.circle(image, (384, 384), 330, (25, 90, 175), -1)
        cv2.rectangle(image, (0, 0), (768, 120), (170, 45, 10), -1)
        cv2.rectangle(image, (0, 650), (768, 768), (180, 55, 15), -1)
        for index in range(18):
            x = 35 + (index % 6) * 125
            y = 165 + (index // 6) * 155
            colour = (210, 55, 20) if index % 2 else (20, 155, 230)
            cv2.circle(image, (x, y), 48, colour, -1)
            cv2.line(image, (x - 60, y - 60), (x + 60, y + 60), (245, 245, 245), 8)
        cv2.putText(image, "NOT A RETINA", (95, 410), cv2.FONT_HERSHEY_SIMPLEX, 2.0, (255, 255, 255), 8)

        result = check_quality(encode(image))

        self.assertFalse(result["passed"], result)
        self.assertFalse(result["retina_identity_passed"], result)
        self.assertIn("not_retinal", result["issue_codes"])

    def test_real_fundus_fixtures_pass_identity_gate(self):
        for name in ("non_referable-original.png", "referable-original.png",
                     "difficult-original.png", "uncertain-original.png"):
            path = ROOT / "docs" / "audit-assets" / name
            result = check_quality(path)
            self.assertTrue(result["retina_identity_passed"], (name, result))
            self.assertNotIn("not_retinal", result["issue_codes"], (name, result))
            self.assertLessEqual(result["identity_metrics"]["warm_ratio"], 1.0, (name, result))

    def test_enhancement_is_deterministic_and_preserves_geometry_and_source(self):
        image = np.zeros((240, 320, 3), dtype=np.uint8)
        cv2.circle(image, (160, 120), 105, (12, 24, 38), -1)
        raw = encode(image)
        first, metadata = enhance_dark_image(raw)
        second, repeated = enhance_dark_image(raw)
        self.assertEqual(first, second)
        self.assertEqual(metadata, repeated)
        self.assertEqual(metadata["version"], ENHANCEMENT_VERSION)
        self.assertEqual((metadata["width"], metadata["height"]), (320, 240))
        self.assertEqual(cv2.imdecode(np.frombuffer(first, np.uint8), cv2.IMREAD_COLOR).shape[:2], (240, 320))
        self.assertEqual(raw, encode(image))


if __name__ == "__main__":
    unittest.main()
