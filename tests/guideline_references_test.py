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
        passages = load_passages()
        self.assertEqual(len({p['metadata']['source'] for p in passages}), 12)
        self.assertTrue(all(p['metadata']['source'].endswith('.md') for p in passages))


if __name__ == '__main__':
    unittest.main()
