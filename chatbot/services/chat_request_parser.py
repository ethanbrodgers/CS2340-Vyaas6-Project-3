# Reads and validates the JSON body of a chat API request.
from chatbot.errors import ChatValidationError
from proj3.services.json_request_reader import JsonRequestReader


class ChatRequestParser:
    """Turn a raw chat API request into a message and optional conversation ID."""

    def parse(self, request):
        """Return the message and conversation ID from a JSON chat request."""
        payload = JsonRequestReader(ChatValidationError).read(request)
        return payload.get("message"), self.__conversation_id(payload)

    @staticmethod
    def __conversation_id(payload):
        conversation_id = payload.get("conversation_id")
        if conversation_id is None:
            return None
        if not JsonRequestReader.is_positive_integer(conversation_id):
            raise ChatValidationError("conversation_id must be a positive integer.")
        return conversation_id
