# Defines the places named in a chat conversation and where each one was found.
from datetime import timedelta

from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from map.services.coordinates import Coordinates


class ChatLocation(models.Model):
    """One named place in one conversation and the outcome of looking it up."""

    MAX_NAME_LENGTH = 120
    MAX_ADDRESS_LENGTH = 255
    # A lookup still pending after this long was interrupted, such as by a server restart.
    PENDING_TIMEOUT = timedelta(minutes=2)

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        LOCATED = "located", "Located"
        NOT_FOUND = "not_found", "Not found"
        FAILED = "failed", "Failed"

    chat = models.ForeignKey("chatbot.Chat", on_delete=models.CASCADE, related_name="locations")
    # The assistant reply that first named this place.
    message = models.ForeignKey(
        "chatbot.ChatMessage", on_delete=models.CASCADE, related_name="locations"
    )
    name = models.CharField(max_length=MAX_NAME_LENGTH)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    # The documented address, or for an approximate pin, how the geocoder described its match.
    address = models.CharField(max_length=MAX_ADDRESS_LENGTH, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    approximate = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"), "chat", name="unique_location_name_per_chat"
            ),
        ]

    def as_dict(self):
        """Return the place as shown on the chat map, reporting stalled lookups as failed."""
        return {
            "name": self.name,
            "status": self.__display_status(),
            "address": self.address,
            "latitude": self.__as_float(self.latitude),
            "longitude": self.__as_float(self.longitude),
            "approximate": self.approximate,
        }

    def is_in_progress(self):
        """Return whether the lookup for this place may still finish."""
        if self.status != self.Status.PENDING:
            return False
        return self.created_at is None or timezone.now() - self.created_at < self.PENDING_TIMEOUT

    def record_located(self, coordinates, address, approximate):
        """Save where the place is and how the location was found."""
        self.status = self.Status.LOCATED
        self.latitude = round(coordinates.latitude, 6)
        self.longitude = round(coordinates.longitude, 6)
        self.address = address[: self.MAX_ADDRESS_LENGTH]
        self.approximate = approximate
        self.save(update_fields=["status", "latitude", "longitude", "address", "approximate"])

    def record_status(self, status):
        """Save an outcome that has no coordinates, such as not found or failed."""
        self.status = status
        self.save(update_fields=["status"])

    @classmethod
    def saved_coordinates_for(cls, address):
        """Return Coordinates already found for this documented address, or None."""
        earlier = (
            cls.objects.filter(
                status=cls.Status.LOCATED, approximate=False, address__iexact=address
            )
            .exclude(latitude=None)
            .exclude(longitude=None)
            .first()
        )
        if earlier is None:
            return None
        return Coordinates.parse(earlier.latitude, earlier.longitude)

    def __display_status(self):
        if self.status == self.Status.PENDING and not self.is_in_progress():
            return self.Status.FAILED.value
        return self.status

    @staticmethod
    def __as_float(value):
        return None if value is None else float(value)
