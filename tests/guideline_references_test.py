"""Original educational references stay intact and outside the RAG input glob."""
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/backend'))
from rag_indexer import load_passages


class GuidelineReferencesTest(unittest.TestCase):
    def test_original_pdfs_match_recorded_downloads(self):
        folder = ROOT / 'services/backend/guidelines/reference_pdfs'
        manifest = json.loads((folder / 'checksums.json').read_text(encoding='utf-8'))
        for filename, expected in manifest['sha256'].items():
            with self.subTest(filename=filename):
                original = (folder / filename).read_bytes()
                self.assertTrue(original.startswith(b'%PDF-'))
                self.assertEqual(hashlib.sha256(original).hexdigest(), expected)

    def test_original_documents_are_not_automatically_trusted_rag_inputs(self):
        # Check membership so a new reference cannot silently replace a curated source.
        expected_sources = {
            'aao-retina.md',
            'ada_diabetes_plate_nutrition.md',
            'ada_glucose_monitoring_2026.md',
            'ada_retinopathy_exercise_2016.md',
            'ada_standards_of_care_2026.md',
            'icmr_diabetes_guidelines.md',
            'iwgdf-foot.md',
            'kdigo-ckd.md',
            'netrascreen_safety_policy.md',
            'nin-diet.md',
            'nin-ifct.md',
            'rssdi-mnt.md',
            'who_physical_activity_2020.md',
        }
        indexed_sources = {passage['metadata']['source'] for passage in load_passages()}
        self.assertSetEqual(indexed_sources, expected_sources)


if __name__ == '__main__':
    unittest.main()
