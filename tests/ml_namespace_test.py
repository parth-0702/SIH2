"""The API and ML service must coexist in one discovery process."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/ml'))
sys.path.insert(0, str(ROOT / 'services/backend'))
import config as api_config
import ml_config
import datasets


class MlNamespaceTest(unittest.TestCase):
    def test_ml_does_not_read_api_settings(self):
        self.assertNotEqual(Path(api_config.__file__).resolve(), Path(ml_config.__file__).resolve())
        self.assertEqual(datasets.CLASS_LABELS, ml_config.CLASS_LABELS)
        self.assertEqual(ml_config.IMAGE_SIZE, (380, 380))
        self.assertEqual(set(ml_config.CLASS_LABELS), {0, 1, 2, 3, 4})


if __name__ == '__main__':
    unittest.main()
