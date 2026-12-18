"""Provider failover stays bounded and retains the same evidence payload."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

from care_rag import _provider_generate


class ProviderFailoverTest(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "retrieved_passages": [{"id": "reviewed-source"}],
            "clinical_context": {"patient_age": 58},
            "eligible_options": [{"id": "assessment"}, {"id": "activity"}],
        }

    def test_hydrogen_default_omits_sampling_and_does_not_switch_models(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.models.generate_content.side_effect = TimeoutError()
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic", "GEMINI_CARE_MODEL": ""}), \
                patch("google.genai.Client", return_value=client):
            with self.assertRaises(TimeoutError):
                _provider_generate(self.payload)
        generate = client.models.generate_content
        generate.assert_called_once()
        self.assertEqual(generate.call_args.kwargs["model"], "gemini-4-hydrogen")
        self.assertIsNone(generate.call_args.kwargs["config"].temperature)

    def test_transient_primary_failure_uses_smaller_model_with_same_payload(self):
        failure = RuntimeError("provider temporarily unavailable")
        failure.code = 504
        client = MagicMock()
        client.__enter__.return_value = client
        client.models.generate_content.side_effect = [failure, MagicMock(text='{"options": []}')]
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic", "GEMINI_CARE_MODEL": "gemini-3.5-flash"}), \
                patch("google.genai.Client", return_value=client):
            self.assertEqual(_provider_generate(self.payload), {"options": []})
        calls = client.models.generate_content.call_args_list
        self.assertEqual([c.kwargs["model"] for c in calls], ["gemini-3.5-flash", "gemini-3.5-flash-lite"])
        self.assertEqual(json.loads(calls[0].kwargs["contents"]), json.loads(calls[1].kwargs["contents"]))

    def test_nontransient_failure_does_not_change_model(self):
        failure = RuntimeError("invalid request")
        failure.code = 400
        client = MagicMock()
        client.__enter__.return_value = client
        client.models.generate_content.side_effect = failure
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic", "GEMINI_CARE_MODEL": "gemini-3.5-flash"}), \
                patch("google.genai.Client", return_value=client):
            with self.assertRaises(RuntimeError):
                _provider_generate(self.payload)
        self.assertEqual(client.models.generate_content.call_count, 1)


if __name__ == "__main__":
    unittest.main()
