# Verifies the chat locations endpoint's responses and permissions.
from django.test import TestCase
from django.urls import reverse

from map.models import ChatLocation
from map.services.coordinates import Coordinates
from map.tests.support import make_chat


class ChatLocationsViewTests(TestCase):
    def setUp(self):
        self.chat, self.user, self.reply = make_chat()
        self.url = reverse("map:locations", args=[self.chat.pk])

    def test_returns_the_owners_locations(self):
        location = ChatLocation.objects.create(chat=self.chat, message=self.reply, name="Asheville, NC")
        location.record_located(Coordinates(35.6, -82.55), "Asheville, NC, United States", True)
        self.client.force_login(self.user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "conversation_id": self.chat.pk,
                "pending": False,
                "locations": [{
                    "name": "Asheville, NC",
                    "status": "located",
                    "address": "Asheville, NC, United States",
                    "latitude": 35.6,
                    "longitude": -82.55,
                    "approximate": True,
                }],
            },
        )

    def test_signed_out_request_is_refused(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"error": "Authentication is required."})

    def test_another_users_conversation_is_not_found(self):
        _, other_user, _ = make_chat("other")
        self.client.force_login(other_user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error": "Conversation not found."})

    def test_missing_conversation_is_not_found(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("map:locations", args=[self.chat.pk + 100]))

        self.assertEqual(response.status_code, 404)

    def test_only_get_is_allowed(self):
        self.client.force_login(self.user)

        self.assertEqual(self.client.post(self.url).status_code, 405)
