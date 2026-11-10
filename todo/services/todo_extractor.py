# Uses a language model to find the lists of user actions in an assistant reply.
import re

from proj3.interfaces.ai_model_interface import AIModelInterface
from proj3.services.json_response_parser import JsonResponseParser
from todo.errors import TodoExtractionError
from todo.models import TodoItem


class TodoExtractor:
    """Turn the action lists in a chat reply into validated todo list data."""

    __LIST_LINE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\S", re.MULTILINE)
    __MAX_LENGTH = 255
    __SYSTEM_PROMPT = """
    You read a reply that a disaster relocation assistant sent to a user.
    Find every list in the reply whose items are actions the user needs to take.
    Ignore lists that only give facts, options to read about, or things other people do.
    Keep each separate list separate, in the order it appears.
    Give each list a short title and copy each action as a short task name.
    Rate each task's priority by the harm of not completing it soon:
      "high" if delaying it could threaten the user's life or safety,
      "medium" if delaying it could cause serious harm that is not life-threatening, such as losing housing, money, or aid,
      "low" if delaying it is not harmful or threatening.
    Return a JSON object and nothing else, with no markdown, following the schema:
        {"lists": [{"title": "short title", "items": [{"name": "task", "priority": "high"}]}]}
    Use an empty lists list when the reply has no list of user actions.
    """

    def __init__(self, ai_model: AIModelInterface):
        self.__ai_model = ai_model
        self.__parser = JsonResponseParser(TodoExtractionError, "Todo")

    def extract(self, reply_text):
        """Return a list of {"title", "items": [{"name", "priority"}]} found in the reply."""
        if not self.__LIST_LINE.search(reply_text or ""):
            return []
        response = self.__ai_model.generate_response(
            self.__SYSTEM_PROMPT, [{"role": "user", "content": reply_text}]
        )
        payload = self.__parser.parse(response)
        lists = payload.get("lists") if isinstance(payload, dict) else None
        if not isinstance(lists, list):
            raise TodoExtractionError("Todo response must be a JSON object with a lists list.")
        return [valid for valid in map(self.__valid_list, lists) if valid["items"]]

    def __valid_list(self, data):
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise TodoExtractionError("Each todo list must be an object with an items list.")
        return {
            "title": self.__valid_text(data.get("title"), "list title"),
            "items": [self.__valid_item(item) for item in data["items"]],
        }

    def __valid_item(self, item):
        if not isinstance(item, dict):
            raise TodoExtractionError("Each todo item must be a JSON object.")
        priority = item.get("priority")
        if priority not in TodoItem.Priority.values:
            raise TodoExtractionError(f"Todo priority {priority!r} is not recognized.")
        return {"name": self.__valid_text(item.get("name"), "task name"), "priority": priority}

    def __valid_text(self, value, field_name):
        if not isinstance(value, str) or not value.strip():
            raise TodoExtractionError(f"Each todo {field_name} must be non-empty text.")
        if len(value.strip()) > self.__MAX_LENGTH:
            raise TodoExtractionError(f"A todo {field_name} is too long.")
        return value.strip()
