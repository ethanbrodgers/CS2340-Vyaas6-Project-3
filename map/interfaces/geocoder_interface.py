# Defines the contract for services that turn an address or place name into map coordinates.
from abc import ABC, abstractmethod
from dataclasses import dataclass

from map.services.coordinates import Coordinates


class GeocodingError(RuntimeError):
    """Raised when the geocoding service cannot be reached or returns an unusable answer."""


@dataclass(frozen=True)
class GeocodeResult:
    """The best match for a query: where it is and how the service described it."""

    coordinates: Coordinates
    description: str


class GeocoderInterface(ABC):
    """Look up where an address or place name is within the United States."""

    @abstractmethod
    def geocode(self, query: str) -> GeocodeResult | None:
        """Return the best match, None when there is no match, or raise GeocodingError."""
