"""Small generated fixtures test contracts, not clinical performance."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services' / 'ml'))
from PIL import Image
from config import CLASS_LABELS, REFERABLE_CLASSES
from datasets import snapshot, validate, discover
from quality import assess
from structures import analyze

class Contracts(unittest.TestCase):
    def test_aptos_and_invalid_grade(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); (root / 'train_images').mkdir()
            Image.new('RGB', (128, 128)).save(root / 'train_images/a.png')
            (root / 'train.csv').write_text('id_code,diagnosis\na,2\n')
            result = validate('aptos2019', root)
            self.assertEqual(result['imagesChecked'], 1)
            self.assertEqual(result['classDistribution']['2'], {'name': 'Moderate NPDR', 'count': 1})
            self.assertEqual(result['patientLevelSeparation'], 'unavailable')
            self.assertIn('id_code', result['patientIdentifier'])
            (root / 'train.csv').write_text('id_code,diagnosis\na,5\n')
            with self.assertRaises(ValueError): validate('aptos2019', root)

    def test_manifest_masks_and_leakage(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            Image.new('RGB', (128, 128)).save(root / 'a.png')
            Image.new('L', (128, 128)).save(root / 'mask.png')
            manifest = root / 'manifest.csv'
            for name in ('idrid', 'messidor2'):
                manifest.write_text('image,split,grade\na.png,test,2\n')
                self.assertEqual(validate(name, root)['imagesChecked'], 1)
            manifest.write_text('image,split,vessel_mask\na.png,training,mask.png\n')
            self.assertEqual(validate('drive', root)['imagesChecked'], 1)
            Image.new('L', (64, 64)).save(root / 'mask.png')
            with self.assertRaises(ValueError): validate('drive', root)
            manifest.write_text('image,split,grade\na.png,train,2\na.png,test,2\n')
            with self.assertRaises(ValueError): validate('idrid', root)
            manifest.write_text('image,split,grade\n../outside.png,test,2\n')
            with self.assertRaises(ValueError): list(discover('idrid', root))
            manifest.write_text('image,split,grade\na.png,test,\n')
            with self.assertRaises(ValueError): validate('messidor2', root)
            Image.new('RGB', (128, 128)).save(root / 'b.png')
            manifest.write_text('image,split,grade,patient_id\na.png,train,2,P1\nb.png,test,2,P1\n')
            with self.assertRaises(ValueError): validate('idrid', root)

    def test_drive_layout(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'training/images').mkdir(parents=True)
            (root / 'training/1st_manual').mkdir()
            Image.new('RGB', (128, 128)).save(root / 'training/images/21_training.tif')
            Image.new('L', (128, 128)).save(root / 'training/1st_manual/21_manual1.gif')
            self.assertEqual(validate('drive', root)['imagesChecked'], 1)

    def test_grade_map_and_referable_threshold(self):
        labels = json.loads((Path(__file__).resolve().parents[1] / 'shared' / 'dr-grades.json').read_text(encoding='utf-8'))
        self.assertEqual([CLASS_LABELS[grade] for grade in range(5)], labels)
        self.assertEqual(REFERABLE_CLASSES, {2, 3, 4})

    def test_aptos_nested_files_submission_and_pointer(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            images = root / 'competition' / 'photos'
            images.mkdir(parents=True)
            Image.new('RGB', (128, 128), (180, 40, 40)).save(images / 'a.jpg')
            Image.new('RGB', (128, 128), (180, 40, 40)).save(images / 'b.jpg')
            (root / 'competition' / 'train.csv').write_text('id_code,diagnosis\na,0\n', encoding='utf-8')
            (root / 'competition' / 'test.csv').write_text('id_code\nb\n', encoding='utf-8')
            (root / 'competition' / 'sample_submission.csv').write_text('id_code,diagnosis\nz,0\n', encoding='utf-8')
            result = validate('aptos2019', root)
            self.assertEqual(result['labelledImages'], 1)
            self.assertEqual(result['unlabelledImages'], 1)
            self.assertEqual(result['testLabels'], 'unavailable')
            self.assertEqual(result['imageExtensions'], ['.jpg'])
            self.assertEqual(snapshot(root)['csvFiles'][0]['columns'][0], 'id_code')
            (root / 'competition' / 'train.csv').write_text('id_code,diagnosis\na,0\na,1\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                validate('aptos2019', root)
            (root / 'competition' / 'train.csv').write_text('id_code,diagnosis\na,0\n', encoding='utf-8')
            (root / 'competition' / 'test.csv').write_text('id_code\na\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                validate('aptos2019', root)
        with tempfile.TemporaryDirectory() as cache, tempfile.TemporaryDirectory() as project:
            cache, project = Path(cache), Path(project)
            (cache / 'train_images').mkdir()
            Image.new('RGB', (64, 64), (180, 40, 40)).save(cache / 'train_images' / 'a.png')
            (cache / 'train.csv').write_text('id_code,diagnosis\na,4\n', encoding='utf-8')
            (project / 'source.json').write_text(json.dumps({'kagglehubReturnPath': str(cache), 'inspectedRoot': str(cache)}), encoding='utf-8')
            self.assertEqual(validate('aptos2019', project)['labelledImages'], 1)
            (cache / 'train.csv').write_text('id_code,diagnosis\na,1\nb,2\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'missing'):
                validate('aptos2019', project)
            (cache / 'train_images' / 'b.png').write_bytes(b'not an image')
            with self.assertRaisesRegex(ValueError, 'corrupt'):
                validate('aptos2019', project)

    def test_idrid_uses_retinopathy_grade_and_existing_masks_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'B. Disease Grading' / '1. Original Images' / 'a. Training Set').mkdir(parents=True)
            (root / 'A. Segmentation' / '1. Microaneurysms').mkdir(parents=True)
            (root / 'A. Segmentation' / '3. Hard Exudates').mkdir(parents=True)
            (root / 'A. Segmentation' / '4. Soft Exudates').mkdir(parents=True)
            Image.new('RGB', (32, 32), (180, 40, 40)).save(root / 'B. Disease Grading' / '1. Original Images' / 'a. Training Set' / 'IDRiD_01.jpg')
            Image.new('RGB', (32, 32), (180, 40, 40)).save(root / 'B. Disease Grading' / '1. Original Images' / 'a. Training Set' / 'IDRiD_02.jpg')
            Image.new('L', (32, 32), 255).save(root / 'A. Segmentation' / '1. Microaneurysms' / 'IDRiD_01_MA.tif')
            Image.new('L', (32, 32), 255).save(root / 'A. Segmentation' / '3. Hard Exudates' / 'IDRiD_01_EX.tif')
            Image.new('L', (32, 32), 255).save(root / 'A. Segmentation' / '4. Soft Exudates' / 'IDRiD_01_SE.tif')
            grading = root / 'B. Disease Grading' / '2. Groundtruths' / 'a. IDRiD_Disease Grading_Training Labels.csv'
            grading.parent.mkdir(parents=True)
            grading.write_text('Image name,Retinopathy grade,Risk of macular edema\nIDRiD_01,3,2\nIDRiD_02,0,1\n', encoding='utf-8')
            records = list(discover('idrid', root))
            by_id = {record['id']: record for record in records}
            self.assertEqual(by_id['IDRiD_01']['grade'], 3)
            self.assertEqual(by_id['IDRiD_02']['grade'], 0)
            self.assertIn('microaneurysms_mask', by_id['IDRiD_01'])
            self.assertNotIn('microaneurysms_mask', by_id['IDRiD_02'])
            self.assertNotIn('exudates_mask', by_id['IDRiD_01'])
            result = validate('idrid', root)
            self.assertEqual(result['maskCoverage'].get('microaneurysms_mask'), 1)
            self.assertIn('not merged', result['exudateAnnotations'])
            self.assertEqual(result['patientLevelSeparation'], 'unavailable')

    def test_messidor_requires_an_explicit_label_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaises(FileNotFoundError):
                validate('messidor2', root)

    def test_recapture_and_missing_optional_models(self):
        image = Image.new('RGB', (256, 256))
        quality = assess(image)
        self.assertEqual(quality['status'], 'UNGRADABLE')
        self.assertTrue(any('field of view is insufficient' in item for item in quality['feedback']))
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder, patch('structures.VESSEL_MODEL_PATH', Path(folder) / 'absent.ts'):
            result = analyze(image, 'vessels')
        self.assertEqual(result['status'], 'not_installed')
        self.assertNotIn('masks', result)

if __name__ == '__main__': unittest.main()
