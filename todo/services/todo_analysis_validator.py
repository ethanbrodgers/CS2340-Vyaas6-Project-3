# Checks a language model's todo analysis before any of it is saved.
from todo.errors import TodoExtractionError
from todo.models import TodoItem
from todo.services.todo_analysis import TodoAnalysis


class TodoAnalysisValidator:
    """Validate new lists and finished task numbers against the open tasks that were sent."""

    __MAX_LENGTH = 255

    def __init__(self, open_task_count):
        self.__open_task_count = open_task_count

    def validate(self, payload):
        """Return a TodoAnalysis, or raise TodoExtractionError when the payload is malformed."""
        if not isinstance(payload, dict) or not isinstance(payload.get("lists"), list):
            raise TodoExtractionError("Todo response must be a JSON object with a lists list.")
        lists = [valid for valid in map(self.__valid_list, payload["lists"]) if valid["items"]]
        return TodoAnalysis(lists, self.__valid_completed(payload.get("completed")))

    def __valid_completed(self, numbers):
        if not isinstance(numbers, list):
            raise TodoExtractionError("Todo completed tasks must be a list of numbers.")
        for number in numbers:
            if not self.__is_open_task_number(number):
                raise TodoExtractionError(f"Todo completed task {number!r} is not an open task.")
        return [number - 1 for number in dict.fromkeys(numbers)]

    def __is_open_task_number(self, number):
        is_integer = isinstance(number, int) and not isinstance(number, bool)
        return is_integer and 1 <= number <= self.__open_task_count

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
