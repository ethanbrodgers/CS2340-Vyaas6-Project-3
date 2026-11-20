# Checks the language model's JSON answer about where each requested place is.
import logging
from dataclasses import dataclass

from map.errors import LocationResolutionError
from map.services.coordinates import Coordinates
from proj3.services.json_response_parser import JsonResponseParser

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DocumentedLocation:
    """What the reference documents state about where a place is; empty when they state nothing."""

    address: str | None = None
    coordinates: Coordinates | None = None


class LocationAnswerChecker:
    """Turn a location answer into DocumentedLocations, keeping only values that pass every check."""

    MAX_ADDRESS_LENGTH = 255

    def __init__(self):
        self.__parser = JsonResponseParser(LocationResolutionError, "Location")

    def check(self, response, names):
        """Return {requested name: DocumentedLocation} for the requested names found in the answer.

        Raises LocationResolutionError when the answer is not a JSON object with a locations list.
        """
        requested = {self.__key(name): name for name in names}
        found = {}
        for entry in self.__entries(response):
            name = requested.get(self.__key(entry.get("name"))) if isinstance(entry, dict) else None
            if name is None:
                logger.warning("Ignoring a location answer entry for an unrequested place.")
                continue
            found.setdefault(name, self.__location(entry))
        return found

    def __entries(self, response):
        payload = self.__parser.parse(response)
        entries = payload.get("locations") if isinstance(payload, dict) else None
        if not isinstance(entries, list):
            raise LocationResolutionError(
                "Location response must be a JSON object with a locations list."
            )
        return entries

    @staticmethod
    def __key(name):
        return name.strip().casefold() if isinstance(name, str) else None

    def __location(self, entry):
        return DocumentedLocation(
            address=self.__address(entry.get("address")),
            coordinates=self.__coordinates(entry.get("latitude"), entry.get("longitude")),
        )

    def __address(self, value):
        if value is None:
            return None
        if isinstance(value, str) and value.strip() and len(value.strip()) <= self.MAX_ADDRESS_LENGTH:
            return value.strip()
        logger.warning("Ignoring a location address that is not short, non-empty text.")
        return None

    @staticmethod
    def __coordinates(latitude, longitude):
        if latitude is None and longitude is None:
            return None
        coordinates = Coordinates.parse(latitude, longitude)
        if coordinates is None:
            logger.warning("Ignoring location coordinates that are missing a value or out of range.")
        return coordinates
