"""Regression tests for retinal image quality heuristics."""
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

from image_qc import check_quality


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


if __name__ == "__main__":
    unittest.main()
