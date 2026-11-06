# Tests the chat API endpoint and request validation.
import json
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from proj3.interfaces.ai_model_interface import AIModelConfigurationError


class ChatAPITests(TestCase):
    @patch("chatbot.views.ChatService")
    def test_returns_assistant_message_and_conversation_id(self, service_class):
        service_class.return_value.send_message.return_value = SimpleNamespace(
            chat_id=9,
            role="assistant",
            content="Consider these next steps.",
        )

        response = self.client.post(
            reverse("chatbot:chat"),
            data=json.dumps({"message": "Where should I go?"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "conversation_id": 9,
                "message": {
                    "role": "assistant",
                    "content": "Consider these next steps.",
                },
            },
        )

    def test_rejects_invalid_json(self):
        response = self.client.post(
            reverse("chatbot:chat"), data="{", content_type="application/json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json())

    def test_rejects_non_post_request(self):
        response = self.client.get(reverse("chatbot:chat"))

        self.assertEqual(response.status_code, 405)

    def test_rejects_non_json_content_type(self):
        response = self.client.post(
            reverse("chatbot:chat"), data={"message": "Hello"}
        )

        self.assertEqual(response.status_code, 415)

    def test_rejects_invalid_conversation_id(self):
        for bad_id in (True, 0, "3"):
            response = self.client.post(
                reverse("chatbot:chat"),
                data=json.dumps({"message": "Hello", "conversation_id": bad_id}),
                content_type="application/json",
            )

            self.assertEqual(response.status_code, 400, bad_id)

    @patch("chatbot.views.ChatService")
    def test_hides_configuration_details_from_user(self, service_class):
        service_class.side_effect = AIModelConfigurationError("ANTHROPIC_API_KEY is not configured.")

        response = self.client.post(
            reverse("chatbot:chat"),
            data=json.dumps({"message": "Hello"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("ANTHROPIC", response.json()["error"])
