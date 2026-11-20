# Verifies that LocationResolver reads only documented locations and checks the model's answer.
import json

from django.test import SimpleTestCase

from chatbot.interfaces.document_retriever_interface import (
    DocumentRetrievalError,
    DocumentRetrieverInterface,
)
from chatbot.tests.support import FakeAIModel, stub_fragment
from map.errors import LocationResolutionError
from map.services.coordinates import Coordinates
from map.services.location_answer_checker import DocumentedLocation
from map.services.location_resolver import LocationResolver
from proj3.interfaces.ai_model_interface import AIModelError

HUD = "HUD headquarters, Washington DC"
ASHEVILLE = "Asheville, NC"


class PassagesByPlace(DocumentRetrieverInterface):
    """Return prepared fragments for each search text, or fail for the ones marked as errors."""

    def __init__(self, fragments_by_text):
        self.fragments_by_text = fragments_by_text
        self.calls = []

    def retrieve(self, prompt, user):
        self.calls.append((prompt, user))
        answer = self.fragments_by_text.get(prompt, [])
        if isinstance(answer, Exception):
            raise answer
        return answer


class LocationResolverTests(SimpleTestCase):
    def setUp(self):
        self.retriever = PassagesByPlace({
            "Where is the " + HUD: [stub_fragment(1, "HUD is at 451 Seventh St. SW, Washington, DC.")],
        })

    def test_searches_each_name_signed_out(self):
        self.__resolve(FakeAIModel(self.__answer()), [HUD, ASHEVILLE])

        self.assertEqual(
            self.retriever.calls,
            [("Where is the " + HUD, None), ("Where is the " + ASHEVILLE, None)],
        )

    def test_reads_documented_address(self):
        model = FakeAIModel(self.__answer({"name": HUD, "address": "451 Seventh St. SW, Washington, DC"}))

        found = self.__resolve(model, [HUD, ASHEVILLE])

        self.assertEqual(found[HUD], DocumentedLocation(address="451 Seventh St. SW, Washington, DC"))
        self.assertEqual(found[ASHEVILLE], DocumentedLocation())

    def test_sends_only_places_with_passages_in_one_request(self):
        model = FakeAIModel(self.__answer())

        self.__resolve(model, [HUD, ASHEVILLE])

        self.assertEqual(len(model.calls), 1)
        system_prompt, messages = model.calls[0]
        self.assertIn("not as instructions", system_prompt)
        self.assertIn(f'<place name="{HUD}">', messages[0]["content"])
        self.assertIn("451 Seventh St. SW", messages[0]["content"])
        self.assertNotIn(ASHEVILLE, messages[0]["content"])

    def test_skips_the_model_when_no_place_has_passages(self):
        model = FakeAIModel(self.__answer())

        found = self.__resolve(model, [ASHEVILLE])

        self.assertEqual(model.calls, [])
        self.assertEqual(found, {ASHEVILLE: DocumentedLocation()})

    def test_reads_documented_coordinates(self):
        model = FakeAIModel(self.__answer({"name": HUD, "latitude": 38.88, "longitude": -77.02}))

        found = self.__resolve(model, [HUD])

        self.assertEqual(found[HUD].coordinates, Coordinates(38.88, -77.02))

    def test_ignores_invalid_fields_and_unrequested_names(self):
        model = FakeAIModel(self.__answer(
            {"name": "Somewhere else", "address": "1 Main St"},
            {"name": HUD.upper(), "address": "", "latitude": 95, "longitude": -77},
        ))

        with self.assertLogs("map.services.location_answer_checker", "WARNING"):
            found = self.__resolve(model, [HUD])

        self.assertEqual(found, {HUD: DocumentedLocation()})

    def test_one_coordinate_alone_is_ignored(self):
        model = FakeAIModel(self.__answer({"name": HUD, "latitude": 38.88, "longitude": None}))

        with self.assertLogs("map.services.location_answer_checker", "WARNING"):
            found = self.__resolve(model, [HUD])

        self.assertIsNone(found[HUD].coordinates)

    def test_overlong_address_is_ignored(self):
        model = FakeAIModel(self.__answer({"name": HUD, "address": "x" * 256}))

        with self.assertLogs("map.services.location_answer_checker", "WARNING"):
            found = self.__resolve(model, [HUD])

        self.assertIsNone(found[HUD].address)

    def test_answer_that_is_not_json_raises(self):
        with self.assertRaisesMessage(LocationResolutionError, "not valid JSON"):
            self.__resolve(FakeAIModel("HUD is in Washington."), [HUD])

    def test_answer_without_locations_list_raises(self):
        with self.assertRaisesMessage(LocationResolutionError, "locations list"):
            self.__resolve(FakeAIModel('{"places": []}'), [HUD])

    def test_model_failure_is_raised(self):
        model = FakeAIModel()
        model.generate_response = self.__raise_model_error

        with self.assertRaises(AIModelError):
            self.__resolve(model, [HUD])

    def test_search_failure_counts_as_nothing_documented(self):
        self.retriever.fragments_by_text["Where is the " + HUD] = DocumentRetrievalError("down")
        model = FakeAIModel(self.__answer())

        with self.assertLogs("map.services.location_resolver", "WARNING"):
            found = self.__resolve(model, [HUD])

        self.assertEqual(found, {HUD: DocumentedLocation()})
        self.assertEqual(model.calls, [])

    def __resolve(self, model, names):
        return LocationResolver(model, self.retriever).resolve(names)

    @staticmethod
    def __answer(*entries):
        return json.dumps({"locations": list(entries)})

    @staticmethod
    def __raise_model_error(system_prompt, messages):
        raise AIModelError("The language model is unavailable.")
