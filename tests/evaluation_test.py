"""Arithmetic contract tests only; these numbers are not model performance."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services/ml'))
from evaluate import classification, segmentation

class Metrics(unittest.TestCase):
    def test_rank_auc_and_undefined(self):
        result = classification([{'truth':0,'predicted':0,'referableProbability':.1}, {'truth':2,'predicted':2,'referableProbability':.9}])
        self.assertEqual(result['referable']['rocAuc'], 1)
        self.assertEqual(result['referable']['f1'], 1)
        self.assertIsNone(classification([])['accuracy'])
        tied = classification([{'truth':0,'predicted':0,'referableProbability':.5}, {'truth':2,'predicted':0,'referableProbability':.5}])
        self.assertEqual(tied['referable']['rocAuc'], .5)

    def test_segmentation(self):
        result = segmentation([1,1,0,0], [1,0,1,0])
        self.assertEqual(result['dice'], .5)
        self.assertAlmostEqual(result['iou'], 1/3)
        self.assertIsNone(segmentation([0], [0])['dice'])

if __name__ == '__main__': unittest.main()
