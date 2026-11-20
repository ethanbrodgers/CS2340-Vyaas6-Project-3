# Controls the chat map: saves places named in replies, looks them up, and lists them for display.
import logging

from chatbot.models import Chat
from map.errors import ChatLocationNotFoundError, LocationResolutionError
from map.interfaces.geocoder_interface import GeocoderInterface, GeocodingError
from map.models import ChatLocation
from map.services.location_resolver import LocationResolver
from map.services.nominatim_geocoder import NominatimGeocoder
from proj3.interfaces.ai_model_interface import AIModelError
from proj3.services.claude_ai_model import ClaudeAIModel

logger = logging.getLogger(__name__)


class ChatLocationService:
    """Coordinate the places in each conversation, from a reply's place names to map pins."""

    def __init__(
        self,
        resolver: LocationResolver | None = None,
        geocoder: GeocoderInterface | None = None,
    ):
        # Both are created on first lookup, so listing locations makes no model client.
        self.__resolver = resolver
        self.__geocoder = geocoder

    @staticmethod
    def add_pending(chat, message, names):
        """Save each name the conversation does not already have as a pending location."""
        known = {name.casefold() for name in chat.locations.values_list("name", flat=True)}
        new_names = list(dict.fromkeys(name for name in names if name.casefold() not in known))
        ChatLocation.objects.bulk_create(
            [ChatLocation(chat=chat, message=message, name=name) for name in new_names],
            # A lookup saving the same name at the same moment should not undo the reply's save.
            ignore_conflicts=True,
        )

    def resolve_pending(self, chat_id):
        """Look up every pending location in the conversation and save each outcome."""
        pending = list(
            ChatLocation.objects.filter(chat_id=chat_id, status=ChatLocation.Status.PENDING)
        )
        if not pending:
            return
        try:
            documented = self.__get_resolver().resolve([location.name for location in pending])
        except (AIModelError, LocationResolutionError):
            logger.exception("Could not find documented locations for chat %s.", chat_id)
            self.__record_all(pending, ChatLocation.Status.FAILED)
            return
        for location in pending:
            self.__place(location, documented[location.name])

    @staticmethod
    def locations_for(user, conversation_id):
        """Return the conversation's map locations, if the conversation belongs to the user."""
        try:
            chat = Chat.get_owned(conversation_id, user)
        except Chat.DoesNotExist as error:
            raise ChatLocationNotFoundError from error
        locations = list(chat.locations.all())
        return {
            "conversation_id": chat.pk,
            "pending": any(location.is_in_progress() for location in locations),
            "locations": [location.as_dict() for location in locations],
        }

    def __place(self, location, documented):
        try:
            self.__locate(location, documented)
        except GeocodingError:
            logger.exception("Could not geocode location %s.", location.pk)
            location.record_status(ChatLocation.Status.FAILED)

    def __locate(self, location, documented):
        if documented.coordinates is not None:
            location.record_located(
                documented.coordinates, documented.address or "", approximate=False
            )
            return
        if documented.address and self.__locate_by_address(location, documented.address):
            return
        self.__locate_by_name(location)

    def __locate_by_address(self, location, address):
        coordinates = ChatLocation.saved_coordinates_for(address)
        if coordinates is None:
            match = self.__get_geocoder().geocode(address)
            coordinates = match.coordinates if match else None
        if coordinates is None:
            return False
        location.record_located(coordinates, address, approximate=False)
        return True

    def __locate_by_name(self, location):
        match = self.__get_geocoder().geocode(location.name)
        if match is None:
            location.record_status(ChatLocation.Status.NOT_FOUND)
            return
        location.record_located(match.coordinates, match.description, approximate=True)

    @staticmethod
    def __record_all(locations, status):
        for location in locations:
            location.record_status(status)

    def __get_resolver(self):
        if self.__resolver is None:
            self.__resolver = LocationResolver(ClaudeAIModel())
        return self.__resolver

    def __get_geocoder(self):
        if self.__geocoder is None:
            self.__geocoder = NominatimGeocoder()
        return self.__geocoder
