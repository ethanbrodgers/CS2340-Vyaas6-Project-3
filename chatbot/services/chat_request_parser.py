# Reads and validates the JSON body of a chat API request.
import json

from chatbot.errors import ChatValidationError


class ChatRequestParser:
    """Turn a raw chat API request into a message and optional conversation ID."""

    def parse(self, request):
        """Return the message and conversation ID from a JSON chat request."""
        self.__check_content_type(request)
        payload = self.__load_payload(request.body)
        return payload.get("message"), self.__conversation_id(payload)

    @staticmethod
    def __check_content_type(request):
        if request.content_type != "application/json":
            raise ChatValidationError("Content-Type must be application/json.", status=415)

    @staticmethod
    def __load_payload(body):
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ChatValidationError("Request body must contain valid JSON.") from error
        if not isinstance(payload, dict):
            raise ChatValidationError("Request body must be a JSON object.")
        return payload

    @staticmethod
    def __conversation_id(payload):
        conversation_id = payload.get("conversation_id")
        if conversation_id is None:
            return None
        # bool is a subclass of int in Python, so reject it explicitly.
        is_integer = isinstance(conversation_id, int) and not isinstance(conversation_id, bool)
        if not is_integer or conversation_id < 1:
            raise ChatValidationError("conversation_id must be a positive integer.")
        return conversation_id
