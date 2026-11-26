# Tests the chat API endpoint and request validation.
import json
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from chatbot.models import Chat, ChatMessage
from chatbot.tests.support import FailingRetriever, FakeAIModel
from proj3.interfaces.ai_model_interface import AIModelConfigurationError


class ChatAPITests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username="apiuser", password="RelocationHelp2026!"
        )
        self.client.force_login(user)

    @patch("chatbot.views.ChatService")
    def test_returns_assistant_message_and_conversation_id(self, service_class):
        sources = [{"number": 1, "title": "FEMA guide", "url": "/documents/3/view/"}]
        service_class.return_value.send_message.return_value = SimpleNamespace(
            chat_id=9,
            as_dict=lambda: {
                "role": "assistant",
                "content": "Consider these next steps [1].",
                "sources": sources,
                "warning": None,
            },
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
                    "content": "Consider these next steps [1].",
                    "sources": sources,
                    "warning": None,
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

    def test_signed_out_users_receive_unauthorized_json(self):
        response = Client().post(
            reverse("chatbot:chat"),
            data=json.dumps({"message": "Hello"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"error": "Authentication is required."})

    def test_lists_only_the_signed_in_users_conversations(self):
        own_chat = Chat.objects.create(user_id=self.client.session["_auth_user_id"])
        ChatMessage.objects.create(
            chat=own_chat,
            role=ChatMessage.Role.USER,
            content="I need a place to stay.",
        )

        response = self.client.get(reverse("chatbot:conversations"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"conversations": [{"id": own_chat.pk, "title": "I need a place to stay."}]},
        )

    def test_returns_owned_conversation_history(self):
        user = get_user_model().objects.get(pk=self.client.session["_auth_user_id"])
        chat = Chat.objects.create(user=user)
        message = ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.USER, content="Hello")

        response = self.client.get(
            reverse("chatbot:conversation", args=[chat.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "conversation_id": chat.pk,
                "messages": [
                    {
                        "id": message.pk,
                        "role": "user",
                        "content": "Hello",
                        "sources": [],
                        "warning": None,
                    }
                ],
            },
        )

    def test_history_endpoint_hides_another_users_conversation(self):
        other_user = get_user_model().objects.create_user(
            username="another-user", password="RelocationHelp2026!"
        )
        chat = Chat.objects.create(user=other_user)

        response = self.client.get(
            reverse("chatbot:conversation", args=[chat.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error": "Conversation not found."})

    def test_deletes_owned_conversation(self):
        chat = Chat.objects.create(user_id=self.client.session["_auth_user_id"])
        ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.USER, content="Hello")

        response = self.client.delete(reverse("chatbot:conversation", args=[chat.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"conversation_id": chat.pk, "deleted": True})
        self.assertFalse(Chat.objects.filter(pk=chat.pk).exists())
        self.assertFalse(ChatMessage.objects.filter(chat_id=chat.pk).exists())

    def test_cannot_delete_another_users_conversation(self):
        other_user = get_user_model().objects.create_user(
            username="another-user", password="RelocationHelp2026!"
        )
        chat = Chat.objects.create(user=other_user)

        response = self.client.delete(reverse("chatbot:conversation", args=[chat.pk]))

        self.assertEqual(response.status_code, 404)
        self.assertTrue(Chat.objects.filter(pk=chat.pk).exists())

    def test_delete_requires_authentication(self):
        chat = Chat.objects.create(user_id=self.client.session["_auth_user_id"])

        response = Client().delete(reverse("chatbot:conversation", args=[chat.pk]))

        self.assertEqual(response.status_code, 401)
        self.assertTrue(Chat.objects.filter(pk=chat.pk).exists())

    def test_conversation_endpoint_rejects_post(self):
        chat = Chat.objects.create(user_id=self.client.session["_auth_user_id"])

        response = self.client.post(reverse("chatbot:conversation", args=[chat.pk]))

        self.assertEqual(response.status_code, 405)
        self.assertTrue(Chat.objects.filter(pk=chat.pk).exists())

    def test_conversation_list_requires_authentication(self):
        response = Client().get(reverse("chatbot:conversations"))

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"error": "Authentication is required."})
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


class ChatAPISourceTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username="sourceuser", password="RelocationHelp2026!"
        )
        self.client.force_login(user)

    @patch("chatbot.services.chat_service.threading.Thread")
    @patch("chatbot.services.reply_generator.VectorDBRetriever", FailingRetriever)
    @patch("chatbot.services.question_classifier.ClaudeAIModel")
    @patch("chatbot.services.chat_service.ClaudeAIModel")
    def test_search_failure_returns_answer_with_warning(
        self, model_class, classifier_model_class, thread_cls
    ):
        model_class.return_value = FakeAIModel("Here is general guidance.")
        classifier_model_class.return_value = FakeAIModel("explanation")

        response = self.client.post(
            reverse("chatbot:chat"),
            data=json.dumps({"message": "Where can I stay?"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        message = response.json()["message"]
        self.assertEqual(message["sources"], [])
        self.assertEqual(message["warning"], ChatMessage.SOURCES_UNAVAILABLE_WARNING)
