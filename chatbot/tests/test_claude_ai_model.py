# Checks that the Claude model wrapper sends valid requests and handles config errors.
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from proj3.interfaces.ai_model_interface import AIModelConfigurationError
from proj3.services.claude_ai_model import ClaudeAIModel


class ClaudeAIModelTests(SimpleTestCase):
    def test_sends_system_prompt_and_history_to_claude(self):
        client = Mock()
        client.messages.create.return_value = SimpleNamespace(
            content=[SimpleNamespace(type="text", text="  A clear answer.  ")]
        )
        model = ClaudeAIModel(client=client, model_name="test-model")
        messages = [{"role": "user", "content": "Where should I go?"}]

        response = model.generate_response("Help with relocation.", messages)

        self.assertEqual(response, "A clear answer.")
        client.messages.create.assert_called_once_with(
            model="test-model",
            max_tokens=16000,
            output_config={"effort": "low"},
            system="Help with relocation.",
            messages=messages,
        )

    @override_settings(ANTHROPIC_MODEL="test-model", ANTHROPIC_API_KEY=None)
    def test_requires_api_key_when_creating_client(self):
        with self.assertLogs("proj3.services.claude_ai_model", level="ERROR"):
            with self.assertRaises(AIModelConfigurationError):
                ClaudeAIModel()

    @override_settings(ANTHROPIC_MODEL=None, ANTHROPIC_API_KEY=None)
    def test_requires_model_configuration(self):
        with self.assertLogs("proj3.services.claude_ai_model", level="ERROR"):
            with self.assertRaises(AIModelConfigurationError):
                ClaudeAIModel()
    @override_settings(ANTHROPIC_MODEL="test-model", ANTHROPIC_API_KEY="test-key")
    def test_uses_default_timeout_and_sdk_retries(self):
        with patch("anthropic.Anthropic") as client_class:
            ClaudeAIModel()

        client_class.assert_called_once_with(api_key="test-key", timeout=60)

    @override_settings(ANTHROPIC_MODEL="test-model", ANTHROPIC_API_KEY="test-key")
    def test_passes_shorter_timeout_and_retry_limit(self):
        with patch("anthropic.Anthropic") as client_class:
            ClaudeAIModel(timeout_seconds=10, max_retries=0)

        client_class.assert_called_once_with(api_key="test-key", timeout=10, max_retries=0)
