"""Leakage and metric contracts for the portable trainer; no dataset downloads."""
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services/ml'))
from train_robust import split_records, metrics


class RobustTrainingTests(unittest.TestCase):
    def records(self, root):
        rows = []
        for grade in range(5):
            for patient in range(20):
                for eye in range(2):
                    name = f'{grade}-{patient}-{eye}'
                    path = root / name
                    path.write_bytes(name.encode())
                    rows.append({'id': name, 'patient_id': f'{grade}-{patient}',
                                 'grade': grade, 'image': path, 'split': 'train'})
        return rows

    def test_split_reproducible_disjoint_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = self.records(Path(folder))
            duplicate = Path(folder) / 'copy'
            duplicate.write_bytes(rows[0]['image'].read_bytes())
            rows.append({**rows[0], 'id': 'copy', 'image': duplicate})
            splits, removed = split_records(rows)
            again, _ = split_records(list(reversed(rows)))
            self.assertEqual(splits, again)
            self.assertEqual(removed['exactDuplicatesRemoved'], 1)
            self.assertEqual(removed['conflictingByteGroupsExcluded'], 0)
            self.assertEqual(sum(map(len, splits.values())), 200)
            seen_patients, seen_hashes = set(), set()
            for part in splits.values():
                patients = {r['patient_id'] for r in part}
                hashes = {r['sha256'] for r in part}
                self.assertFalse(patients & seen_patients)
                self.assertFalse(hashes & seen_hashes)
                self.assertEqual({r['grade'] for r in part}, set(range(5)))
                seen_patients |= patients
                seen_hashes |= hashes

    def test_conflicting_duplicate_excluded(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = self.records(Path(folder))
            rows.append({**rows[0], 'id': 'conflict', 'grade': 4})
            splits, info = split_records(rows)
            self.assertEqual(info['conflictingByteGroupsExcluded'], 1)
            self.assertEqual(sum(map(len, splits.values())), 199)
            self.assertFalse(any(r['id'] in {rows[0]['id'], 'conflict'} for part in splits.values() for r in part))

    def test_insufficient_groups_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, 'five independent'):
                split_records(self.records(Path(folder))[:8])

    def test_metrics_perfect_and_collapsed(self):
        truth = list(range(5)) * 3
        perfect = metrics(truth, np.eye(5)[truth])
        self.assertEqual(perfect['qwk'], 1.)
        self.assertEqual(perfect['macroF1'], 1.)
        self.assertEqual(perfect['referableThreshold'], .5)
        self.assertEqual(perfect['referableAtThreshold']['sensitivity'], 1.)
        self.assertEqual(perfect['referableAtThreshold']['specificity'], 1.)
        collapsed = metrics(truth, np.tile([1., 0., 0., 0., 0.], (15, 1)))
        self.assertEqual(collapsed['accuracy'], .2)
        self.assertEqual(collapsed['perClass'][4]['recall'], 0.)
        self.assertEqual(collapsed['referableAtThreshold']['sensitivity'], 0.)
        # Probability-thresholded referable is not the same as argmax grade>=2.
        soft = np.tile([.4, .05, .2, .2, .15], (15, 1))
        soft = soft / soft.sum(1, keepdims=True)
        thresholded = metrics(truth, soft, referable_threshold=.5)
        self.assertEqual(thresholded['referableAtThreshold']['tp'] + thresholded['referableAtThreshold']['fn'], 9)
        self.assertGreater(thresholded['referableAtThreshold']['sensitivity'], 0.)

    def test_training_and_interrupted_resume(self):
        import json
        import torch
        from PIL import Image
        from torch import nn
        import inference  # Bind the real EfficientNet constructor before the patch below.
        import train_robust

        class TinyModel(nn.Module):
            def __init__(self):
                super().__init__()
                self.features = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(3, 4))
                self.classifier = nn.Sequential(nn.Dropout(.4), nn.Linear(4, 5))
            def forward(self, x):
                return self.classifier(self.features(x))

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            splits = {}
            for part in ('train', 'validation', 'test'):
                splits[part] = []
                for grade in range(5):
                    path = root / f'{part}-{grade}.png'
                    Image.new('RGB', (16, 16), (grade * 45, 80, 120)).save(path)
                    splits[part].append({'image': path, 'id': path.stem, 'grade': grade,
                                         'sha256': train_robust.sha256_file(path)})
            args = SimpleNamespace(root=root, runs_dir=root / 'runs', epochs=3, warmup_epochs=1,
                                   batch_size=2, accumulate=2, lr=.001, patience=6, seed=42,
                                   referable_threshold=.5, resume=None, random_init=True,
                                   evaluate_test=True, dataset='fixture', confirm=True, prepare_only=False)
            original_save = train_robust.atomic_save

            def interrupted(value, path):
                original_save(value, path)
                if path.name == 'last.pth' and value['epoch'] == 1:
                    raise InterruptedError('simulated cloud shutdown')

            with patch('torchvision.models.efficientnet_b4', side_effect=lambda **kw: TinyModel()), \
                 patch('train.select_device', return_value=torch.device('cpu')), \
                 patch('ml_config.IMAGE_SIZE', (16, 16)):
                with patch('train_robust.atomic_save', side_effect=interrupted):
                    with self.assertRaises(InterruptedError):
                        train_robust.fit(args, splits, {}, 0)
                args.resume = next(args.runs_dir.glob('*/last.pth'))
                resumed = train_robust.fit(args, splits, {}, 0)
                args.resume = None
                uninterrupted = train_robust.fit(args, splits, {}, 0)
            resumed_meta = json.loads((resumed / 'classifier.meta.json').read_text())
            full_meta = json.loads((uninterrupted / 'classifier.meta.json').read_text())
            self.assertEqual(resumed_meta['history'], full_meta['history'])
            self.assertEqual(resumed_meta['test'], full_meta['test'])
            self.assertEqual(resumed_meta['test']['n'], 5)
            state = torch.load(resumed / 'classifier.pth', weights_only=True)
            TinyModel().load_state_dict(state, strict=True)


if __name__ == '__main__':
    unittest.main()
