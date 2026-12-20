"""Provider failover stays bounded and retains the same evidence payload."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

from care_rag import _provider_generate, _draft_deadline, _gemini_request_limits


class ProviderFailoverTest(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "retrieved_passages": [{"id": section, "section_id": section} for section in
                                   ("ada-assessment", "ada-plate", "ada-glucose-monitoring")],
            "clinical_context": {"patient_age": 58},
            "eligible_options": [{"id": "assessment"}, {"id": "activity"}],
        }

    def test_explicit_hydrogen_omits_sampling_and_does_not_switch_models(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.models.generate_content.side_effect = TimeoutError()
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic", "GEMINI_CARE_MODEL": "gemini-4-hydrogen"}), \
                patch("google.genai.Client", return_value=client) as factory:
            with self.assertRaises(TimeoutError):
                _provider_generate(self.payload)
        self.assertEqual(factory.call_args.kwargs["http_options"].timeout, 85_000)
        generate = client.models.generate_content
        generate.assert_called_once()
        self.assertEqual(generate.call_args.kwargs["model"], "gemini-4-hydrogen")
        self.assertIsNone(generate.call_args.kwargs["config"].temperature)
        self.assertEqual(generate.call_args.kwargs["config"].thinking_config.thinking_level.value, "MEDIUM")

    def test_default_calls_lite_directly_and_records_actual_target(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.models.generate_content.return_value.text = '{"options":[],"_provider_model":"incorrect"}'
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic", "GEMINI_CARE_MODEL": ""}), patch("google.genai.Client", return_value=client):
            result = _provider_generate(self.payload)
        client.models.generate_content.assert_called_once()
        self.assertEqual(client.models.generate_content.call_args.kwargs["model"], "gemini-3.5-flash-lite")
        self.assertEqual(result["_provider_model"], "gemini-3.5-flash-lite")

    def test_sdk_transport_limits_and_retry(self):
        import httpx
        for error, expected_calls in [(httpx.ConnectTimeout, 2), (httpx.ReadTimeout, 1)]:
            seen = []
            def fail(transport, request):
                self.assertEqual(request.headers["X-Server-Timeout"], "82")
                self.assertEqual(json.loads(request.content)["generationConfig"]["responseJsonSchema"]["properties"]["options"]["maxItems"], 2)
                seen.append(request.extensions["timeout"].copy())
                raise error("synthetic timeout")
            with self.subTest(error=error), patch.dict(os.environ, {
                    "GEMINI_API_KEY": "synthetic", "GEMINI_CARE_MODEL": "gemini-4-hydrogen"}), \
                    patch.object(httpx.HTTPTransport, "handle_request", fail):
                with self.assertRaises(error):
                    _provider_generate(self.payload)
                self.assertEqual(len(seen), expected_calls)
                for limits in seen:
                    self.assertEqual(limits["connect"], 2.5)
                    self.assertEqual(limits["read"], 85)

    def test_validation_retry_shares_initial_budget(self):
        import httpx
        request = httpx.Request("POST", "https://example.invalid", extensions={"timeout": {"read": 85}})
        token = _draft_deadline.set(110)
        try:
            with patch("care_rag.time.monotonic", return_value=80):
                _gemini_request_limits(request)
            self.assertEqual(request.headers["X-Server-Timeout"], "22")
            self.assertEqual(request.extensions["timeout"]["read"], 25)
            with patch("care_rag.time.monotonic", return_value=100), self.assertRaises(TimeoutError):
                _gemini_request_limits(request)
        finally:
            _draft_deadline.reset(token)

    def test_transient_primary_failure_uses_smaller_model_with_same_payload(self):
        failure = RuntimeError("provider temporarily unavailable")
        failure.code = 504
        client = MagicMock()
        client.__enter__.return_value = client
        client.models.generate_content.side_effect = [failure, MagicMock(text='{"options": []}')]
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic", "GEMINI_CARE_MODEL": "gemini-3.5-flash"}), \
                patch("google.genai.Client", return_value=client):
            self.assertEqual(_provider_generate(self.payload), {"options": [], "_provider_model": "gemini-3.5-flash-lite"})
        calls = client.models.generate_content.call_args_list
        self.assertEqual([c.kwargs["model"] for c in calls], ["gemini-3.5-flash", "gemini-3.5-flash-lite"])
        self.assertEqual(json.loads(calls[0].kwargs["contents"]), json.loads(calls[1].kwargs["contents"]))

    def test_hydrogen_503_retries_with_lite(self):
        failure = RuntimeError("unavailable")
        failure.code = 503
        client = MagicMock()
        client.__enter__.return_value = client
        client.models.generate_content.side_effect = [failure, MagicMock(text='{"options": []}')]
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic", "GEMINI_CARE_MODEL": "gemini-4-hydrogen"}), patch("google.genai.Client", return_value=client):
            self.assertEqual(_provider_generate(self.payload), {"options": [], "_provider_model": "gemini-3.5-flash-lite"})
        self.assertEqual([call.kwargs["model"] for call in client.models.generate_content.call_args_list],
                         ["gemini-4-hydrogen", "gemini-3.5-flash-lite"])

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
