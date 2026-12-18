"""Calibration regressions. Never fit against the held-out labels in these tests."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services/ml'))
from calibration import fit_temperature, load_profile, metrics, scale, select


class CalibrationTests(unittest.TestCase):
    def test_overconfidence_and_rank_preservation(self):
        x = np.tile([5., 0., 0., 0., 0.], (100, 1))
        y = np.array([0] * 60 + [1, 2, 3, 4] * 10)
        temperature = fit_temperature(x, y)
        self.assertGreater(temperature, 1)
        temps, _, _ = select(x, y)
        adjusted = scale(x, temps)
        self.assertTrue(np.array_equal(adjusted.argmax(1), x.argmax(1)))
        before, after = metrics(x, y), metrics(adjusted, y)
        for key in ('ece', 'brier', 'nll'):
            self.assertLess(after[key], before[key])

    def test_profile_requires_matching_model_and_improvement(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'model.pth'
            profile = path.with_suffix('.calibration.json')
            self.assertIsNone(load_profile(path, 'test'))
            data = dict(method='temperature-v1', dataset='IDRiD', temperatures=[1.] * 5,
                        checkpointSha256='test', approved=False)
            profile.write_text(json.dumps(data))
            self.assertIsNone(load_profile(path, 'test'))
            with self.assertRaises(ValueError):
                load_profile(path, 'other')
            same = dict(nll=.2, ece=.1, brier=.2)
            data.update(approved=True, inputFingerprint='a'*64, testBefore=same, testAfter=same)
            profile.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load_profile(path, 'test')
            data['temperatures'][0] = -1.
            profile.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load_profile(path, 'test')


if __name__ == '__main__':
    unittest.main()
