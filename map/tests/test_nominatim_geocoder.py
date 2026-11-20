# Verifies the Nominatim geocoder's request, response checks, failures, and rate limit.
import json

import requests
from django.test import SimpleTestCase, override_settings

from documents.tests.ingestion_support import FakeSession, make_response
from map.interfaces.geocoder_interface import GeocodeResult, GeocodingError
from map.services.coordinates import Coordinates
from map.services.nominatim_geocoder import NominatimGeocoder

URL = NominatimGeocoder.SEARCH_URL
ASHEVILLE = {"lat": "35.5951", "lon": "-82.5515", "display_name": "Asheville, Buncombe County, NC"}


class NominatimGeocoderTests(SimpleTestCase):
    def setUp(self):
        self.sleeps = []

    @override_settings(MAP_GEOCODER_USER_AGENT="TestApp/2.0")
    def test_searches_united_states_with_app_name_and_timeout(self):
        session = self.__session([ASHEVILLE])

        self.__geocoder(session).geocode("  Asheville, NC  ")

        self.assertEqual(
            session.last_kwargs["params"],
            {"q": "Asheville, NC", "format": "jsonv2", "limit": 1, "countrycodes": "us"},
        )
        self.assertEqual(session.last_kwargs["headers"], {"User-Agent": "TestApp/2.0"})
        self.assertEqual(session.last_kwargs["timeout"], NominatimGeocoder.TIMEOUT)

    def test_removes_periods_from_compass_directions(self):
        session = self.__session([ASHEVILLE])

        self.__geocoder(session).geocode("451 7th Street, S.W., Washington, D.C. 20410")

        self.assertEqual(
            session.last_kwargs["params"]["q"], "451 7th Street, SW, Washington, D.C. 20410"
        )

    def test_returns_first_match(self):
        result = self.__geocoder(self.__session([ASHEVILLE])).geocode("Asheville, NC")

        self.assertEqual(
            result,
            GeocodeResult(Coordinates(35.5951, -82.5515), "Asheville, Buncombe County, NC"),
        )

    def test_no_match_returns_none(self):
        self.assertIsNone(self.__geocoder(self.__session([])).geocode("Qwertyville"))

    def test_timeout_raises_geocoding_error(self):
        session = FakeSession({URL: requests.Timeout("slow")})

        with self.assertRaisesMessage(GeocodingError, "too long"):
            self.__geocoder(session).geocode("Asheville, NC")

    def test_connection_failure_raises_geocoding_error(self):
        session = FakeSession({URL: requests.ConnectionError("offline")})

        with self.assertRaisesMessage(GeocodingError, "Could not reach"):
            self.__geocoder(session).geocode("Asheville, NC")

    def test_error_status_raises_geocoding_error(self):
        session = FakeSession({URL: make_response(status=500, body=b"[]")})

        with self.assertRaisesMessage(GeocodingError, "HTTP 500"):
            self.__geocoder(session).geocode("Asheville, NC")

    def test_unusable_responses_raise_geocoding_error(self):
        for body in [
            b"<html>busy</html>",
            b'{"lat": "35"}',
            json.dumps(["Asheville"]).encode(),
            json.dumps([{**ASHEVILLE, "lat": "135"}]).encode(),
            json.dumps([{**ASHEVILLE, "display_name": ""}]).encode(),
        ]:
            with self.subTest(body=body):
                session = FakeSession({URL: make_response(body=body)})
                with self.assertRaises(GeocodingError):
                    self.__geocoder(session).geocode("Asheville, NC")

    def test_empty_query_raises_without_a_request(self):
        session = self.__session([ASHEVILLE])

        with self.assertRaises(GeocodingError):
            self.__geocoder(session).geocode("  ")

        self.assertEqual(session.requested, [])

    def test_waits_between_back_to_back_requests(self):
        geocoder = self.__geocoder(self.__session([ASHEVILLE]))

        geocoder.geocode("Asheville, NC")
        geocoder.geocode("Asheville, NC")

        self.assertTrue(self.sleeps)
        self.assertTrue(0 < self.sleeps[-1] <= NominatimGeocoder.MIN_INTERVAL_SECONDS)

    def __geocoder(self, session):
        return NominatimGeocoder(session=session, sleep=self.sleeps.append)

    @staticmethod
    def __session(matches):
        return FakeSession({URL: make_response(body=json.dumps(matches).encode())})
