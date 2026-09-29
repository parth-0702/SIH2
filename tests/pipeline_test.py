"""Architecture contract. Random weights are not a trained checkpoint or a clinical result."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services' / 'ml'))
from train import assign_holdout

class Holdout(unittest.TestCase):
    def test_patient_groups_stay_together(self):
        records = [{'id': f'img{i}', 'patient_id': f'P{i // 2}', 'image': Path(f'{i}.png')} for i in range(20)]
        train, holdout = assign_holdout(records, 0.5)
        train_patients = {record['patient_id'] for record in train}
        holdout_patients = {record['patient_id'] for record in holdout}
        self.assertTrue(train_patients.isdisjoint(holdout_patients))
        self.assertTrue(train and holdout)

    def test_drive_and_messidor_are_refused(self):
        from train import labelled_training_records
        with self.assertRaises(ValueError):
            labelled_training_records('drive')
        with self.assertRaises(ValueError):
            labelled_training_records('messidor2')

@unittest.skipUnless(importlib.util.find_spec('torch'), 'torch not installed')
class RandomForward(unittest.TestCase):
    def test_head_preprocessing_and_gradcam_shapes(self):
        import torch
        from PIL import Image
        from inference import build_classifier, build_transforms, explain
        torch.manual_seed(42)
        model = build_classifier().eval()
        self.assertEqual(model.classifier[1].in_features, 1792)
        self.assertEqual(model.classifier[1].out_features, 5)
        self.assertEqual(model.classifier[0].p, 0.4)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'fundus.png'
            Image.new('RGB', (96, 64), (160, 50, 40)).save(path)
            with Image.open(path) as image:
                tensor = build_transforms()(image.convert('RGB')).unsqueeze(0)
        self.assertEqual(tuple(tensor.shape), (1, 3, 380, 380))
        logits, grade, cam = explain(model, tensor)
        self.assertEqual(tuple(logits.shape), (1, 5))
        self.assertIn(grade, range(5))
        self.assertEqual(cam.ndim, 2)
        self.assertTrue(torch.isfinite(logits).all())
        self.assertTrue((cam >= 0).all() and (cam <= 1).all())

if __name__ == '__main__':
    unittest.main()
