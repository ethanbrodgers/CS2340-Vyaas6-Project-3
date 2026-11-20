# Verifies the ChatLocation model's display data, progress checks, and saved coordinates.
from datetime import timedelta
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from map.models import ChatLocation
from map.services.coordinates import Coordinates
from map.tests.support import make_chat


class ChatLocationTests(TestCase):
    def setUp(self):
        self.chat, self.user, self.reply = make_chat()

    def test_located_place_as_dict(self):
        location = self.__location("HUD headquarters, Washington DC")

        location.record_located(Coordinates(38.8836, -77.0225), "451 Seventh St. SW", False)
        location.refresh_from_db()

        self.assertEqual(
            location.as_dict(),
            {
                "name": "HUD headquarters, Washington DC",
                "status": "located",
                "address": "451 Seventh St. SW",
                "latitude": 38.8836,
                "longitude": -77.0225,
                "approximate": False,
            },
        )

    def test_new_pending_place_is_in_progress(self):
        location = self.__location("Asheville, NC")

        self.assertTrue(location.is_in_progress())
        self.assertEqual(location.as_dict()["status"], "pending")

    def test_stalled_pending_place_is_reported_failed(self):
        location = self.__location("Asheville, NC")
        later = timezone.now() + ChatLocation.PENDING_TIMEOUT + timedelta(seconds=1)

        with patch("map.models.timezone.now", return_value=later):
            self.assertFalse(location.is_in_progress())
            self.assertEqual(location.as_dict()["status"], "failed")

    def test_finished_place_is_not_in_progress(self):
        location = self.__location("Asheville, NC")

        location.record_status(ChatLocation.Status.NOT_FOUND)

        self.assertFalse(location.is_in_progress())

    def test_name_is_unique_per_chat_without_regard_to_case(self):
        self.__location("Asheville, NC")

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.__location("ASHEVILLE, nc")

    def test_same_name_is_allowed_in_another_chat(self):
        other_chat, _, other_reply = make_chat("other")
        self.__location("Asheville, NC")

        ChatLocation.objects.create(chat=other_chat, message=other_reply, name="Asheville, NC")

        self.assertEqual(ChatLocation.objects.count(), 2)

    def test_saved_coordinates_come_from_documented_addresses_only(self):
        documented = self.__location("IRS office")
        documented.record_located(Coordinates(42.33, -83.05), "985 Michigan Ave, Detroit", False)
        approximate = self.__location("Detroit")
        approximate.record_located(Coordinates(42.0, -83.0), "Detroit, Michigan", True)

        self.assertEqual(
            ChatLocation.saved_coordinates_for("985 michigan ave, detroit"),
            Coordinates(42.33, -83.05),
        )
        self.assertIsNone(ChatLocation.saved_coordinates_for("Detroit, Michigan"))

    def test_deleting_chat_deletes_its_locations(self):
        self.__location("Asheville, NC")

        self.chat.delete()

        self.assertEqual(ChatLocation.objects.count(), 0)

    def __location(self, name):
        return ChatLocation.objects.create(chat=self.chat, message=self.reply, name=name)


class CoordinatesTests(SimpleTestCase):
    def test_accepts_numbers_and_numeric_text_in_range(self):
        self.assertEqual(Coordinates.parse("38.5", -77), Coordinates(38.5, -77.0))

    def test_rejects_missing_out_of_range_and_non_numeric_values(self):
        for latitude, longitude in [
            (None, -77),
            (91, 0),
            (0, -181),
            ("north", 0),
            (True, 0),
            (float("nan"), 0),
            ([1], 0),
        ]:
            with self.subTest(latitude=latitude, longitude=longitude):
                self.assertIsNone(Coordinates.parse(latitude, longitude))
