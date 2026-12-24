"""Offline contract tests for AI provider request/response handling.

All HTTP calls are mocked; these tests never contact paid AI APIs.
"""

import io
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from services.ai_pipeline import (
    AIProviderError,
    create_development_plan,
    review_development_plan,
    _post_json,
)


class AIProviderContractTests(unittest.TestCase):
    def test_openai_requires_key_and_model_before_network_call(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("services.ai_pipeline._post_json") as post:
                with self.assertRaisesRegex(AIProviderError, "OPENAI_API_KEY"):
                    create_development_plan("title", "instruction")
                post.assert_not_called()

        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=True):
            with patch("services.ai_pipeline._post_json") as post:
                with self.assertRaisesRegex(AIProviderError, "OPENAI_MODEL"):
                    create_development_plan("title", "instruction")
                post.assert_not_called()

    def test_openai_success_uses_responses_api_and_extracts_text(self):
        output = {"output": [{"content": [
            {"type": "reasoning", "text": "not user-facing"},
            {"type": "output_text", "text": "Implementation plan"},
        ]}]}
        with patch.dict(os.environ, {
            "OPENAI_API_KEY": "test-openai-key",
            "OPENAI_MODEL": "test-openai-model",
        }, clear=True):
            with patch("services.ai_pipeline._post_json", return_value=output) as post:
                plan, model = create_development_plan("Safe task", "Do not execute code")
        self.assertEqual(plan, "Implementation plan")
        self.assertEqual(model, "test-openai-model")
        url, headers, payload = post.call_args.args
        self.assertEqual(url, "https://api.openai.com/v1/responses")
        self.assertEqual(headers["Authorization"], "Bearer test-openai-key")
        self.assertEqual(payload["model"], "test-openai-model")
        self.assertEqual(payload["max_output_tokens"], 2500)

    def test_openai_empty_response_is_rejected(self):
        with patch.dict(os.environ, {
            "OPENAI_API_KEY": "test-key", "OPENAI_MODEL": "test-model"
        }, clear=True):
            with patch("services.ai_pipeline._post_json", return_value={"output": []}):
                with self.assertRaisesRegex(AIProviderError, "empty response"):
                    create_development_plan("title", "instruction")

    def test_gemini_requires_key_and_model_before_network_call(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("services.ai_pipeline._post_json") as post:
                with self.assertRaisesRegex(AIProviderError, "GEMINI_API_KEY"):
                    review_development_plan("title", "instruction", "plan")
                post.assert_not_called()

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch("services.ai_pipeline._post_json") as post:
                with self.assertRaisesRegex(AIProviderError, "GEMINI_MODEL"):
                    review_development_plan("title", "instruction", "plan")
                post.assert_not_called()

    def test_gemini_success_extracts_candidate_text(self):
        output = {"candidates": [{"content": {"parts": [
            {"text": "APPROVE PLAN — reviewed"}
        ]}}]}
        with patch.dict(os.environ, {
            "GEMINI_API_KEY": "test-gemini-key",
            "GEMINI_MODEL": "test-gemini-model",
        }, clear=True):
            with patch("services.ai_pipeline._post_json", return_value=output) as post:
                review, model = review_development_plan("title", "instruction", "plan")
        self.assertEqual(review, "APPROVE PLAN — reviewed")
        self.assertEqual(model, "test-gemini-model")
        url, headers, payload = post.call_args.args
        self.assertIn("/models/test-gemini-model:generateContent", url)
        self.assertEqual(headers["x-goog-api-key"], "test-gemini-key")
        self.assertEqual(payload["generationConfig"]["maxOutputTokens"], 2500)

    def test_gemini_malformed_or_empty_response_is_rejected(self):
        with patch.dict(os.environ, {
            "GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "test-model"
        }, clear=True):
            for output in (
                {"candidates": []},
                {"candidates": [{"content": {"parts": [{"text": "  "}]}}]},
            ):
                with self.subTest(output=output):
                    with patch("services.ai_pipeline._post_json", return_value=output):
                        with self.assertRaisesRegex(AIProviderError, "empty response"):
                            review_development_plan("title", "instruction", "plan")

    def test_http_error_body_is_not_disclosed(self):
        error = HTTPError(
            "https://provider.invalid",
            401,
            "unauthorized",
            hdrs=None,
            fp=io.BytesIO(b"private-provider-detail"),
        )
        with patch("services.ai_pipeline.urlopen", side_effect=error):
            with self.assertRaises(AIProviderError) as raised:
                _post_json("https://provider.invalid", {}, {})
        self.assertIn("HTTP 401", str(raised.exception))
        self.assertNotIn("private-provider-detail", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
