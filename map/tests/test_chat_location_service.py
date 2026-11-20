# Verifies how ChatLocationService saves, looks up, and lists the places in a conversation.
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from map.errors import ChatLocationNotFoundError, LocationResolutionError
from map.models import ChatLocation
from map.services.chat_location_service import ChatLocationService
from map.services.coordinates import Coordinates
from map.services.location_answer_checker import DocumentedLocation
from map.tests.support import FakeGeocoder, StubResolver, geocoding_error, make_chat, match
from proj3.interfaces.ai_model_interface import AIModelError

HUD = "HUD headquarters, Washington DC"
HUD_ADDRESS = "451 Seventh St. SW, Washington, DC 20410"
ASHEVILLE = "Asheville, NC"


class AddPendingTests(TestCase):
    def setUp(self):
        self.chat, self.user, self.reply = make_chat()

    def test_saves_each_new_name_as_pending(self):
        ChatLocationService.add_pending(self.chat, self.reply, [HUD, ASHEVILLE])

        locations = list(self.chat.locations.all())
        self.assertEqual([location.name for location in locations], [HUD, ASHEVILLE])
        self.assertTrue(all(location.status == "pending" for location in locations))
        self.assertTrue(all(location.message == self.reply for location in locations))

    def test_skips_names_the_chat_already_has_whatever_their_status(self):
        ChatLocationService.add_pending(self.chat, self.reply, [ASHEVILLE])
        self.chat.locations.update(status=ChatLocation.Status.NOT_FOUND)

        ChatLocationService.add_pending(self.chat, self.reply, ["asheville, nc", HUD])

        self.assertEqual(
            sorted(self.chat.locations.values_list("name", "status")),
            [(ASHEVILLE, "not_found"), (HUD, "pending")],
        )


class ResolvePendingTests(TestCase):
    def setUp(self):
        self.chat, self.user, self.reply = make_chat()
        self.geocoder = FakeGeocoder()

    def test_documented_coordinates_are_used_directly(self):
        resolver = StubResolver({HUD: DocumentedLocation(HUD_ADDRESS, Coordinates(38.88, -77.02))})

        location = self.__resolve_one(HUD, resolver)

        self.assertEqual((location.status, location.approximate), ("located", False))
        self.assertEqual(float(location.latitude), 38.88)
        self.assertEqual(self.geocoder.queries, [])

    def test_documented_address_is_geocoded(self):
        self.geocoder.answers[HUD_ADDRESS] = match(38.8836, -77.0225)

        location = self.__resolve_one(HUD, self.__documented_address())

        self.assertEqual((location.status, location.approximate), ("located", False))
        self.assertEqual(location.address, HUD_ADDRESS)
        self.assertEqual(self.geocoder.queries, [HUD_ADDRESS])

    def test_reuses_coordinates_saved_for_the_same_address(self):
        other_chat, _, other_reply = make_chat("other")
        earlier = ChatLocation.objects.create(chat=other_chat, message=other_reply, name="HUD")
        earlier.record_located(Coordinates(38.8836, -77.0225), HUD_ADDRESS, False)

        location = self.__resolve_one(HUD, self.__documented_address())

        self.assertEqual(float(location.longitude), -77.0225)
        self.assertEqual(self.geocoder.queries, [])

    def test_unmatched_address_falls_back_to_approximate_name_lookup(self):
        self.geocoder.answers[HUD] = match(38.9, -77.0, "Washington, District of Columbia")

        location = self.__resolve_one(HUD, self.__documented_address())

        self.assertEqual((location.status, location.approximate), ("located", True))
        self.assertEqual(location.address, "Washington, District of Columbia")
        self.assertEqual(self.geocoder.queries, [HUD_ADDRESS, HUD])

    def test_undocumented_place_is_looked_up_by_name(self):
        self.geocoder.answers[ASHEVILLE] = match(35.6, -82.55, "Asheville, NC")

        location = self.__resolve_one(ASHEVILLE, StubResolver())

        self.assertEqual((location.status, location.approximate), ("located", True))

    def test_place_with_no_match_is_not_found(self):
        location = self.__resolve_one("Qwertyville", StubResolver())

        self.assertEqual(location.status, "not_found")

    def test_geocoding_failure_fails_only_that_place(self):
        self.geocoder.answers = {HUD: geocoding_error(), ASHEVILLE: match(35.6, -82.55)}
        ChatLocationService.add_pending(self.chat, self.reply, [HUD, ASHEVILLE])

        with self.assertLogs("map.services.chat_location_service", "ERROR"):
            self.__service(StubResolver()).resolve_pending(self.chat.pk)

        self.assertEqual(self.__statuses(), {HUD: "failed", ASHEVILLE: "located"})

    def test_resolver_failure_fails_every_pending_place(self):
        for error in (AIModelError("down"), LocationResolutionError("bad JSON")):
            with self.subTest(error=error):
                self.chat.locations.all().delete()
                ChatLocationService.add_pending(self.chat, self.reply, [HUD, ASHEVILLE])

                with self.assertLogs("map.services.chat_location_service", "ERROR"):
                    self.__service(StubResolver(error=error)).resolve_pending(self.chat.pk)

                self.assertEqual(self.__statuses(), {HUD: "failed", ASHEVILLE: "failed"})

    def test_only_pending_places_are_looked_up(self):
        ChatLocationService.add_pending(self.chat, self.reply, [HUD, ASHEVILLE])
        self.chat.locations.filter(name=HUD).update(status=ChatLocation.Status.NOT_FOUND)
        resolver = StubResolver()

        self.__service(resolver).resolve_pending(self.chat.pk)

        self.assertEqual(resolver.calls, [[ASHEVILLE]])

    def test_chat_without_pending_places_makes_no_calls(self):
        resolver = StubResolver()

        self.__service(resolver).resolve_pending(self.chat.pk)

        self.assertEqual(resolver.calls, [])

    def __resolve_one(self, name, resolver):
        ChatLocationService.add_pending(self.chat, self.reply, [name])
        self.__service(resolver).resolve_pending(self.chat.pk)
        return self.chat.locations.get(name=name)

    def __service(self, resolver):
        return ChatLocationService(resolver=resolver, geocoder=self.geocoder)

    @staticmethod
    def __documented_address():
        return StubResolver({HUD: DocumentedLocation(address=HUD_ADDRESS)})

    def __statuses(self):
        return dict(self.chat.locations.values_list("name", "status"))


class LocationsForTests(TestCase):
    def setUp(self):
        self.chat, self.user, self.reply = make_chat()

    def test_lists_locations_and_whether_any_are_pending(self):
        ChatLocationService.add_pending(self.chat, self.reply, [ASHEVILLE])

        result = ChatLocationService.locations_for(self.user, self.chat.pk)

        self.assertEqual(result["conversation_id"], self.chat.pk)
        self.assertTrue(result["pending"])
        self.assertEqual([location["name"] for location in result["locations"]], [ASHEVILLE])

    def test_finished_lookups_are_not_pending(self):
        ChatLocationService.add_pending(self.chat, self.reply, [ASHEVILLE])
        self.chat.locations.update(status=ChatLocation.Status.NOT_FOUND)

        self.assertFalse(ChatLocationService.locations_for(self.user, self.chat.pk)["pending"])

    def test_refuses_another_users_or_a_signed_out_request(self):
        _, other_user, _ = make_chat("other")

        for user in (other_user, AnonymousUser()):
            with self.subTest(user=user), self.assertRaises(ChatLocationNotFoundError):
                ChatLocationService.locations_for(user, self.chat.pk)
