# Shared fakes and builders for chat map tests, so tests never call a model or the network.
from django.contrib.auth import get_user_model

from chatbot.models import Chat, ChatMessage
from map.interfaces.geocoder_interface import GeocodeResult, GeocoderInterface, GeocodingError
from map.services.coordinates import Coordinates
from map.services.location_answer_checker import DocumentedLocation


class FakeGeocoder(GeocoderInterface):
    """Answer each query with a prepared result, None, or error, and record every query."""

    def __init__(self, answers=None):
        self.answers = answers or {}
        self.queries = []

    def geocode(self, query):
        self.queries.append(query)
        answer = self.answers.get(query)
        if isinstance(answer, Exception):
            raise answer
        return answer


class StubResolver:
    """Stand in for LocationResolver with fixed documented locations, or a fixed error."""

    def __init__(self, documented=None, error=None):
        self.documented = documented or {}
        self.error = error
        self.calls = []

    def resolve(self, names):
        self.calls.append(list(names))
        if self.error is not None:
            raise self.error
        return {name: self.documented.get(name, DocumentedLocation()) for name in names}


def match(latitude, longitude, description="Matched place"):
    """Return a geocoder result for the given point."""
    return GeocodeResult(Coordinates(latitude, longitude), description)


def geocoding_error():
    """Return the error a geocoder raises when its service cannot be used."""
    return GeocodingError("Nominatim took too long to respond.")


def make_chat(username="owner"):
    """Return a saved chat, its owner, and an assistant reply in it."""
    user, _ = get_user_model().objects.get_or_create(username=username)
    chat = Chat.objects.create(user=user)
    reply = ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.ASSISTANT, content="Reply")
    return chat, user, reply
