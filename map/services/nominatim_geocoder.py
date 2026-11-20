# Looks up places with OpenStreetMap's Nominatim search service, one request per second at most.
import re
import threading
import time

import requests
from django.conf import settings

from map.interfaces.geocoder_interface import GeocodeResult, GeocoderInterface, GeocodingError
from map.services.coordinates import Coordinates


class NominatimGeocoder(GeocoderInterface):
    """Find United States places through Nominatim within its usage policy."""

    SEARCH_URL = "https://nominatim.openstreetmap.org/search"
    # Seconds to connect, and to wait for the response.
    TIMEOUT = (5, 10)
    # Nominatim's usage policy allows at most one request per second from an application.
    MIN_INTERVAL_SECONDS = 1.0
    __rate_lock = threading.Lock()
    __last_request_at = None
    # Compass directions written with periods, such as "S.W." or "N.".
    __DOTTED_DIRECTION = re.compile(r"\b[NSEW]\.(?:[NSEW]\.)?(?=[\s,]|$)")

    def __init__(self, session=None, sleep=time.sleep):
        self.__session = session or requests.Session()
        self.__sleep = sleep

    def geocode(self, query):
        """Return the best United States match for the query, or None when nothing matches."""
        if not isinstance(query, str) or not query.strip():
            raise GeocodingError("A place name or address is required.")
        results = self.__search(self.__search_text(query))
        if not results:
            return None
        return self.__result(results[0])

    @classmethod
    def __search_text(cls, query):
        # Nominatim finds "451 7th Street SW" but not "451 7th Street S.W.".
        return cls.__DOTTED_DIRECTION.sub(
            lambda match: match.group(0).replace(".", ""), query.strip()
        )

    def __search(self, query):
        response = self.__rate_limited_get(query)
        if response.status_code != 200:
            raise GeocodingError(f"Nominatim returned HTTP {response.status_code}.")
        try:
            results = response.json()
        except ValueError as error:
            raise GeocodingError("Nominatim returned a response that was not JSON.") from error
        if not isinstance(results, list):
            raise GeocodingError("Nominatim returned a response that was not a list.")
        return results

    def __rate_limited_get(self, query):
        # The lock is held through the request so requests from every thread stay a second apart.
        cls = type(self)
        with cls.__rate_lock:
            self.__wait_for_turn()
            try:
                return self.__get(query)
            finally:
                cls.__last_request_at = time.monotonic()

    def __wait_for_turn(self):
        last = type(self).__last_request_at
        if last is None:
            return
        remaining = self.MIN_INTERVAL_SECONDS - (time.monotonic() - last)
        if remaining > 0:
            self.__sleep(remaining)

    def __get(self, query):
        try:
            return self.__session.get(
                self.SEARCH_URL,
                params={"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "us"},
                headers={"User-Agent": settings.MAP_GEOCODER_USER_AGENT},
                timeout=self.TIMEOUT,
            )
        except requests.Timeout as error:
            raise GeocodingError("Nominatim took too long to respond.") from error
        except requests.RequestException as error:
            raise GeocodingError(f"Could not reach Nominatim: {error}") from error

    @staticmethod
    def __result(match):
        if not isinstance(match, dict):
            raise GeocodingError("Nominatim returned a match that was not an object.")
        coordinates = Coordinates.parse(match.get("lat"), match.get("lon"))
        if coordinates is None:
            raise GeocodingError("Nominatim returned a match without valid coordinates.")
        description = match.get("display_name")
        if not isinstance(description, str) or not description.strip():
            raise GeocodingError("Nominatim returned a match without a description.")
        return GeocodeResult(coordinates, description.strip())
