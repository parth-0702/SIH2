"""Small, offline tests. No retinal images or GPU needed."""
import json
from pathlib import Path
import sys
import unittest
import numpy as np
from sklearn.metrics import log_loss

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"services/ml"))
from r2_calibrate import METHODS, apply_map, fit_maps, measure, select
from r2_frozen import verify_splits


class CalibrationTests(unittest.TestCase):
    def test_metrics(self):
        p = np.array([[.8,.2,0,0,0],[.8,.2,0,0,0]])
        y = np.array([0,1])
        values, bins = measure(p, y)
        self.assertAlmostEqual(values["ECE"], .3)
        self.assertAlmostEqual(values["Brier"], .68)
        self.assertAlmostEqual(values["LogLoss"], log_loss(y, p, labels=list(range(5))))
        self.assertEqual(len(bins), 1)

    def test_saved_profile(self):
        rng = np.random.default_rng(5)
        z = rng.normal(size=(150,5))
        y = np.arange(150)%5
        params = fit_maps(z,y)
        saved = json.loads(json.dumps(params))
        selected, losses = select(z,y,[{"sha256":str(i)} for i in range(len(y))])
        self.assertEqual(losses[selected], min(losses.values()))
        for method in METHODS:
            p = apply_map(z,method,saved)
            np.testing.assert_allclose(p,apply_map(z,method,params))
            np.testing.assert_allclose(p.sum(1),1.)
            self.assertTrue((p >= 0).all())
            if method == "Temperature":
                np.testing.assert_array_equal(p.argmax(1),z.argmax(1))

    def test_overlap(self):
        a = dict(id="a",grade=1,sha256="a",patient_id="one")
        b = dict(id="b",grade=1,sha256="b",patient_id="two")
        contract = dict(train=[a],validation=[])
        verify_splits(dict(**contract,calibration=[b]),contract)
        for key in ("id","sha256","patient_id"):
            with self.assertRaises(ValueError):
                verify_splits(dict(**contract,calibration=[{**b,key:a[key]}]),contract)


if __name__ == "__main__":
    unittest.main()
