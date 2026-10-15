"""Hosted API defaults must not load vector models into small instances."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services/backend'))
import rag_indexer


class RagMemoryTest(unittest.TestCase):
    def test_hosted_startup_is_lexical_unless_explicitly_enabled(self):
        with patch.dict(os.environ, {'ENVIRONMENT': 'production', 'RENDER': 'true', 'RAG_ENABLED': 'true'}, clear=True), \
                patch.object(rag_indexer, '_startup_started', False), patch.object(rag_indexer.threading, 'Thread') as thread:
            rag_indexer.start_background_index()
            thread.assert_not_called()
            self.assertTrue(rag_indexer.load_passages())

    def test_vector_startup_still_supports_explicit_opt_in(self):
        with patch.dict(os.environ, {'ENVIRONMENT': 'production', 'RAG_ENABLED': 'true', 'RAG_VECTOR_ENABLED': 'true'}, clear=True), \
                patch.object(rag_indexer, '_startup_started', False), patch.object(rag_indexer.threading, 'Thread') as thread:
            rag_indexer.start_background_index()
            thread.return_value.start.assert_called_once()


if __name__ == '__main__':
    unittest.main()
