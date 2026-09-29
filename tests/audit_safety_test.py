"""Regression tests for audit fixes. Fixture numbers are not model performance."""
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'services/ml'))
from app import review_context
from evaluate import classification
from datasets import validate
from PIL import Image

class Safety(unittest.TestCase):
    def test_no_automatic_clearance_and_disagreement(self):
        result=review_context([.05,.4,.3,.15,.1],{'status':'BORDERLINE'})
        self.assertTrue(result['reviewRequired'])
        self.assertFalse(result['screeningClearance'])
        self.assertEqual(len(result['reviewReasons']),3)
        self.assertGreaterEqual(result['normalizedEntropy'],0)
        self.assertLessEqual(result['normalizedEntropy'],1)

    def test_partial_patient_ids_are_not_verified(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ('a','b'): Image.new('RGB',(32,32)).save(root/f'{name}.png')
            (root/'manifest.csv').write_text('image,split,grade,patient_id\na.png,train,0,P1\nb.png,test,2,\n')
            self.assertEqual(validate('idrid',root)['patientLevelSeparation'],'PARTIAL_IDENTIFIERS')

    def test_calibration_and_average_precision_ties(self):
        result=classification([{'truth':0,'predicted':0,'referableProbability':.5,'confidence':.8}, {'truth':2,'predicted':0,'referableProbability':.5,'confidence':.8}])
        self.assertAlmostEqual(result['calibration']['ece'],.3)
        self.assertEqual(result['referable']['averagePrecision'],.5)
        self.assertEqual(len(result['errors']['falseNegatives']),1)
        self.assertEqual(result['perClass'][2]['recall'],0)

if __name__=='__main__': unittest.main()
