"""Schema and arithmetic reconciliation tests for scripts/evaluate_r1_retake.py."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import evaluate_r1_retake as eval_script  # noqa: E402


class R1RetakeEvalTests(unittest.TestCase):
    def test_evaluation_reconciles_20_pairs(self):
        results = eval_script.run_evaluation()
        self.assertEqual(results["benchmark_type"], "controlled_synthetic_degradation")
        self.assertEqual(results["total_images"], 20)
        self.assertEqual(len(results["records"]), 20)

        s = results["summary"]
        self.assertEqual(s["before_gradable"] + s["before_ungradable"], 20)
        self.assertEqual(s["after_gradable"] + s["after_ungradable"], 20)
        self.assertGreater(s["before_ungradable"], 0)
        self.assertLess(s["after_ungradable"], s["before_ungradable"])
        self.assertEqual(
            s["ungradable_reduction_count"],
            s["before_ungradable"] - s["after_ungradable"],
        )


if __name__ == "__main__":
    unittest.main()
