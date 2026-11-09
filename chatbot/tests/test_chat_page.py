# Verifies that the browser chat page is routed and rendered correctly.
import json
import re
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from chatbot.models import Chat


class ChatPageTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="chatuser", password="RelocationHelp2026!"
        )
        self.client.force_login(self.user)

    def test_chat_page_renders_with_api_url_and_csrf_token(self):
        response = self.client.get(reverse("chatbot:page"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "chatbot/chat.html")
        self.assertContains(response, 'data-api-url="/api/chat/"')
        self.assertContains(response, 'data-conversations-url="/api/conversations/"')
        self.assertContains(response, 'id="chat-conversations"')
        self.assertContains(response, 'id="chat-new"')
        self.assertContains(response, 'id="chat-map-toggle"')
        self.assertContains(response, 'aria-pressed="false"')
        self.assertContains(response, 'id="chat-map-panel"')
        self.assertContains(response, '<h1 id="map-title">Map</h1>')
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
            as_dict=lambda: {"role": "assistant", "content": "A sample reply."},
        )
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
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

    def test_conversation_delete_requires_csrf_token(self):
        chat = Chat.objects.create(user=self.user)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.delete(reverse("chatbot:conversation", args=[chat.pk]))

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Chat.objects.filter(pk=chat.pk).exists())

    def test_signed_out_users_are_redirected_to_login(self):
        response = Client().get(reverse("chatbot:page"))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("login")))
