# Verifies that the browser chat page is routed and rendered correctly.
import json
import re
from types import SimpleNamespace
from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse


class ChatPageTests(TestCase):
    def test_root_renders_chat_page_with_api_url_and_csrf_token(self):
        response = self.client.get(reverse("chatbot:page"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "chatbot/chat.html")
        self.assertContains(response, 'data-api-url="/api/chat/"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertContains(response, "I'm an AI assistant for practical relocation guidance")
        self.assertContains(response, "broad age ranges")
        self.assertContains(response, "accessibility or housing needs")
        self.assertContains(response, "Share only what you're comfortable sharing")
        self.assertContains(response, "please don't include names or exact addresses")

    @patch("chatbot.views.ChatService")
    def test_page_csrf_token_allows_chat_api_post(self, service_class):
        service_class.return_value.send_message.return_value = SimpleNamespace(
            chat_id=12,
            role="assistant",
            content="A sample reply.",
        )
        client = Client(enforce_csrf_checks=True)
        page = client.get(reverse("chatbot:page"))
        csrf_token = re.search(
            rb'name="csrfmiddlewaretoken" value="([^"]+)"',
            page.content,
        ).group(1).decode()

        response = client.post(
            reverse("chatbot:chat"),
            data=json.dumps({"message": "Test message"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, 200)
