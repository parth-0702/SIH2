"""Synthetic engineering contracts; no trained weights or clinical claims."""
import copy
import hashlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services/ml'))
from safety import finite, sha256_file, dataset_identity, resume_contract, validate_resume, new_run, write_json
from datasets import validate
from evaluate import classification, segmentation


class Safety(unittest.TestCase):
    def test_checkpoint_hash(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'weights'; p.write_bytes(b'checkpoint')
            self.assertEqual(sha256_file(p), hashlib.sha256(b'checkpoint').hexdigest())
            self.assertEqual(sha256_file(p), sha256_file(p))
            with self.assertRaises(FileNotFoundError): sha256_file(p.with_name('missing'))

    def test_numerical_contracts(self):
        finite([[.2] * 5], shape=(1, 5), probability=True, normalized=True)
        for value in ([], [np.nan], [np.inf], [-np.inf], ['text']):
            with self.subTest(value=value), self.assertRaises(ValueError): finite(value)
        for value in ([.1] * 5, [-.1, 1.1], [1.2]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                finite(value, probability=True, normalized=True)
        with self.assertRaises(ValueError): finite([[1]], shape=(1, 5))
        for value in ([np.nan], [], [0.5]):
            with self.assertRaises(ValueError): segmentation(value, value)
        with self.assertRaises(ValueError): classification([{'truth': 1, 'predicted': 2, 'referableProbability': np.nan}])
        with self.assertRaises(ValueError): classification([{'truth': 1.0, 'predicted': 2, 'referableProbability': .2}])

    def test_dataset_identity_and_resume(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'a.png'; Image.new('RGB', (16, 16), 'red').save(p)
            records = [{'image': p, 'id': 'A', 'grade': 2, 'split': 'train'}]
            contract = resume_contract(records, [], 'fixture', 3, 1, .001, 42)
            saved = {'contract': contract, 'epoch': 1, 'model': {}, 'optimizer': {}, 'history': [], 'rngState': []}
            validate_resume(saved, copy.deepcopy(contract))
            for key in ('id', 'grade', 'split', 'patient_id'):
                altered = copy.deepcopy(records); altered[0][key] = 3 if key == 'grade' else 'changed'
                expected = resume_contract(altered, [], 'fixture', 3, 1, .001, 42)
                with self.subTest(key=key), self.assertRaises(ValueError): validate_resume(saved, expected)
            for key in ('classes', 'model', 'preprocessing', 'training'):
                expected = copy.deepcopy(contract); expected[key] = 'changed'
                with self.assertRaises(ValueError): validate_resume(saved, expected)
            with self.assertRaises(ValueError): validate_resume({}, contract)
            Image.new('RGB', (16, 16), 'blue').save(p)
            with self.assertRaises(ValueError): validate_resume(saved, resume_contract(records, [], 'fixture', 3, 1, .001, 42))
            self.assertFalse(dataset_identity(records, 'fixture')['patientIdentifiersComplete'])

    def test_dataset_rejections_and_content_leakage(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); manifest = root / 'manifest.csv'
            Image.new('RGB', (16, 16), 'red').save(root / 'a.png')
            (root / 'b.png').write_bytes((root / 'a.png').read_bytes())
            for rows in ('', 'a.png,unknown,0\n', 'a.png,train,5\n', 'missing.png,train,0\n',
                         'a.png,train,0\nb.png,test,0\n', 'a.png,train,0\na.png,train,0\n'):
                manifest.write_text('image,split,grade\n' + rows)
                with self.subTest(rows=rows), self.assertRaises((ValueError, FileNotFoundError)):
                    validate('idrid', root)
            (root / 'a.png').write_bytes(b'corrupt')
            manifest.write_text('image,split,grade\na.png,train,0\n')
            with self.assertRaisesRegex(ValueError, 'corrupt'): validate('idrid', root)
            with self.assertRaises(FileNotFoundError): validate('idrid', root / 'absent')

    def test_runs_and_metadata_never_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = new_run(folder), new_run(folder)
            self.assertNotEqual(a, b)
            p = a / 'run.json'; write_json(p, {'id': 1})
            with self.assertRaises(FileExistsError): write_json(p, {'id': 2})
            self.assertIn('1', p.read_text())

    def test_enhancement_is_optional_and_preserves_source(self):
        from quality import assess, enhance
        source = Image.fromarray(np.random.default_rng(4).integers(30, 200, (64, 80, 3), dtype=np.uint8))
        original = source.tobytes()
        result = enhance(source)
        self.assertEqual(source.tobytes(), original)
        self.assertEqual(result.size, source.size)
        self.assertFalse(assess(source)['thresholdsValidated'])

    def test_model_quality_gate_rejects_posters_and_accepts_fundus(self):
        from quality import assess
        poster_pixels = np.full((512, 512, 3), (150, 75, 35), dtype=np.uint8)
        poster_pixels[:90, :, :] = (10, 50, 175)
        poster_pixels[420:, :, :] = (15, 60, 185)
        for row in range(3):
            for column in range(6):
                y, x = 120 + row * 105, 45 + column * 85
                poster_pixels[y:y + 55, x:x + 55] = (230, 155, 20) if (row + column) % 2 else (20, 80, 220)
        poster = Image.fromarray(poster_pixels)
        fundus = Image.open(Path(__file__).resolve().parents[1] / 'docs' / 'audit-assets' / 'non_referable-original.png').convert('RGB')
        self.assertEqual(assess(poster)['status'], 'UNGRADABLE')
        self.assertFalse(assess(poster)['measurements']['fundusIdentity'])
        self.assertNotEqual(assess(fundus)['status'], 'UNGRADABLE')
        self.assertTrue(assess(fundus)['measurements']['fundusIdentity'])

    def test_missing_anatomy_models_are_explicit(self):
        from anatomy import describe
        with tempfile.TemporaryDirectory() as folder, patch('anatomy.MODELS', Path(folder)):
            self.assertEqual(describe(Image.new('RGB', (32, 32)))['status'], 'not_installed')

    def test_attention_overlay_marks_only_strong_regions(self):
        from gradcam import render_attention_overlay
        cam = np.zeros((8, 8), dtype=np.float32)
        cam[2:5, 3:6] = np.array([[.6, .8, .6], [.8, 1, .8], [.6, .8, .6]])
        overlay = np.asarray(render_attention_overlay(cam, (64, 64)))
        self.assertEqual(overlay.shape, (64, 64, 4))
        self.assertEqual(overlay.dtype, np.uint8)
        self.assertEqual(int(overlay[0, 0, 3]), 0)
        self.assertGreater(int(overlay[..., 3].max()), 200)
        self.assertLess(np.count_nonzero(overlay[..., 3]), 64 * 64)

    def test_attention_overlay_uses_three_relative_influence_colours(self):
        from gradcam import render_attention_overlay
        cam = np.zeros((16, 16), dtype=np.float32)
        cam[2:14, 2:14] = .5
        cam[5:12, 5:12] = .72
        cam[7:10, 7:10] = 1
        overlay = np.asarray(render_attention_overlay(cam, (128, 128)))
        visible_colours = set(map(tuple, overlay[overlay[..., 3] > 150, :3]))
        self.assertIn((53, 212, 255), visible_colours)
        self.assertIn((255, 194, 51), visible_colours)
        self.assertIn((255, 55, 95), visible_colours)

    def test_attention_never_marks_outside_retinal_field(self):
        from gradcam import render_attention_overlay, retinal_field_mask
        for name, source in (
            ('bright-circle', self._fundus((96, 96), (48, 48), 42, 150)),
            ('dark-circle', self._fundus((96, 96), (48, 48), 42, 24)),
            ('edge-cropped', self._fundus((120, 80), (105, 40), 65, 110)),
        ):
            with self.subTest(name=name):
                cam = np.ones((12, 12), dtype=np.float32)
                overlay = np.asarray(render_attention_overlay(cam, source.size, source))
                field = retinal_field_mask(source, source.size)
                self.assertEqual(np.count_nonzero(overlay[..., 3][~field]), 0)
                self.assertGreater(np.count_nonzero(overlay[..., 3][field]), 0)

    @staticmethod
    def _fundus(size, center, radius, intensity):
        yy, xx = np.ogrid[:size[1], :size[0]]
        field = (xx - center[0]) ** 2 + (yy - center[1]) ** 2 <= radius ** 2
        pixels = np.zeros((size[1], size[0], 3), dtype=np.uint8)
        pixels[field] = (intensity, max(8, intensity // 2), max(5, intensity // 3))
        return Image.fromarray(pixels)


@unittest.skipUnless(importlib.util.find_spec('torch'), 'optional torch is not installed')
class TorchSafety(unittest.TestCase):
    def test_lesion_fusion_uses_raw_and_four_lesion_channels(self):
        import torch
        from train_lesion_fusion import fusion_head
        head = fusion_head().eval()
        raw = torch.tensor([[1., 2., 3., 4., 5.]])
        lesions = torch.zeros(1, 4, 8, 8)
        baseline = head(raw, lesions)
        self.assertTrue(torch.allclose(baseline, raw))
        with torch.no_grad():
            head.linear.weight[0, 5] = 2
        lesions[:, 0] = 1
        self.assertGreater(float(head(raw, lesions)[0, 0].detach()), float(baseline[0, 0].detach()))
        with self.assertRaises(ValueError): head(raw, torch.zeros(1, 3, 8, 8))

    def test_gradcam_signal_validation_and_hook_cleanup(self):
        import torch
        from gradcam import explain
        class Model(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.features = torch.nn.Sequential(torch.nn.Conv2d(3, 2, 1, bias=False))
                torch.nn.init.constant_(self.features[0].weight, 1)
            def forward(self, x):
                score = self.features(x).mean((1, 2, 3)).unsqueeze(1)
                return score * torch.arange(1, 6)
        model = Model().eval()
        tensor = torch.arange(3 * 8 * 8, dtype=torch.float32).reshape(1, 3, 8, 8)
        with patch.object(torch.autograd, 'grad', wraps=torch.autograd.grad) as gradient_call:
            logits, grade, cam = explain(model, tensor)
        self.assertEqual(grade, 4); self.assertEqual(tuple(logits.shape), (1, 5))
        self.assertEqual(cam.shape, (8, 8)); self.assertAlmostEqual(float(cam.max()), 1)
        targeted_score = gradient_call.call_args.args[0]
        self.assertAlmostEqual(float(targeted_score.detach()), float(logits[0, grade]))
        self.assertAlmostEqual(float(targeted_score.detach()), float(logits[0].max()))
        self.assertTrue(all(parameter.requires_grad for parameter in model.parameters()))
        for bad in (torch.empty(0, 3, 8, 8), torch.full((1, 3, 8, 8), float('nan')), torch.ones(1, 3, 8, 8)):
            with self.assertRaises(ValueError): explain(model, bad)
            self.assertFalse(model.features[-1]._forward_hooks)
        model.train()
        with self.assertRaises(ValueError): explain(model, tensor)
        model.eval()
        with patch.object(model, 'forward', return_value=torch.full((1, 5), float('nan'))):
            with self.assertRaises(ValueError): explain(model, tensor)
        with patch.object(model, 'forward', return_value=torch.ones(1, 4)):
            with self.assertRaises(ValueError): explain(model, tensor)
        self.assertFalse(model.features[-1]._forward_hooks)

    def test_optional_mask_shape_and_finite_contracts(self):
        import torch
        from structures import analyze
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'fixture.ts'; p.write_bytes(b'not loaded; fake boundary')
            for output in (torch.zeros(1, 2, 512, 512), torch.full((1, 1, 512, 512), float('inf'))):
                with patch('structures.VESSEL_MODEL_PATH', p), patch('structures.load', return_value=lambda _: output):
                    result = analyze(Image.new('RGB', (32, 32)), 'vessels')
                    self.assertEqual(result['status'], 'error')
                    self.assertNotIn('masks', result)

    def test_checkpoint_output_exclusive(self):
        from safety import save_checkpoint
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'a.pth'; save_checkpoint({'a': 1}, p)
            original = sha256_file(p)
            with self.assertRaises(FileExistsError): save_checkpoint({'a': 2}, p)
            self.assertEqual(sha256_file(p), original)

    def test_structure_training_export_and_missing_annotation(self):
        import torch
        from train_structures import fit_segmentation, score_masks
        with tempfile.TemporaryDirectory() as folder, patch('train_structures.SIZE', 8):
            p = Path(folder) / 'model.ts'
            row = (torch.rand(3, 8, 8), torch.ones(1, 8, 8), torch.ones(1, 8, 8))
            model = fit_segmentation([row], 1, 1, p)
            self.assertEqual(tuple(torch.jit.load(str(p))(torch.rand(1, 3, 8, 8)).shape), (1, 1, 8, 8))
            self.assertEqual(score_masks(model, [row])['n'], 1)
            with self.assertRaises(FileExistsError): fit_segmentation([row], 1, 1, p)
            unavailable = (row[0], row[1], torch.zeros(1, 8, 8))
            with self.assertRaisesRegex(ValueError, 'no available'):
                fit_segmentation([unavailable], 1, 1, Path(folder) / 'absent.ts')

    def test_training_and_resume_real_optimizer_on_tiny_model(self):
        import torch
        from train import _fit
        from torchvision import transforms
        def model(): return torch.nn.Sequential(torch.nn.Flatten(), torch.nn.Linear(3 * 4 * 4, 5))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); p = root / 'image.png'; Image.new('RGB', (4, 4), 'red').save(p)
            records = [{'image': p, 'id': 'one', 'grade': 2, 'split': 'train'}]
            with patch('inference.build_classifier', model), patch('inference.build_transforms', lambda: transforms.ToTensor()):
                first = _fit(records, 2, 1, .001, root / 'first/model.pth', None, dataset='fixture')
                resumed = _fit(records, 2, 1, .001, root / 'resumed/model.pth', None, resume=root / 'first/epoch-0001.pth', dataset='fixture')
                self.assertEqual(first['history'], resumed['history'])
                self.assertEqual(len(first['checkpointSha256']), 64)
                self.assertTrue((root / 'first/epoch-0001.pth').is_file())
                altered = [{**records[0], 'id': 'different-same-count'}]
                with self.assertRaisesRegex(ValueError, 'Incompatible'):
                    _fit(altered, 2, 1, .001, root / 'bad/model.pth', None, resume=root / 'first/epoch-0001.pth', dataset='fixture')


if __name__ == '__main__': unittest.main()
