# A checked latitude and longitude pair, shared by every source of map coordinates.
import math
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Coordinates:
    """A point on the map, always within the valid latitude and longitude ranges."""

    latitude: float
    longitude: float

    @classmethod
    def parse(cls, latitude, longitude):
        """Return Coordinates for two numbers (or numeric text) in range, otherwise None."""
        lat = cls.__number(latitude)
        lon = cls.__number(longitude)
        if lat is None or lon is None:
            return None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        return cls(lat, lon)

    @staticmethod
    def __number(value):
        # bool is a subclass of int, but true/false is never a coordinate.
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal, str)):
            return None
        try:
            number = float(value)
        except ValueError:
            return None
        return number if math.isfinite(number) else None
