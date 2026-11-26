# Lists, validates, saves, and deletes the stored chatbot tests.
from chatbot.services.chat_service import ChatService
from proj3.services.json_request_reader import JsonRequestReader
from testing.errors import ChatTestNotFoundError, ChatTestValidationError
from testing.models import ChatTest


class ChatTestService:
    """Manage the shared list of chatbot tests."""

    __MAX_IDEAL_ANSWER_LENGTH = 8000
    # field: (label shown in errors, maximum length)
    __FIELDS = {
        "name": ("Name", ChatTest.MAX_NAME_LENGTH),
        "question": ("Question", ChatService.MAX_MESSAGE_LENGTH),
        "ideal_answer": ("Ideal answer", __MAX_IDEAL_ANSWER_LENGTH),
    }

    def list_tests(self):
        """Return every test as a dict, ordered by name."""
        return [test.as_dict() for test in self.__with_authors()]

    def create(self, payload, user):
        """Validate the payload and save a new test credited to the user."""
        return ChatTest.objects.create(created_by=user, **self.__validated(payload))

    def update(self, test_id, payload):
        """Validate the payload and replace an existing test's fields."""
        test = self.get(test_id)
        for field, value in self.__validated(payload).items():
            setattr(test, field, value)
        test.save()
        return test

    def delete(self, test_id):
        """Delete one test."""
        self.get(test_id).delete()

    def get(self, test_id):
        """Return one test, or raise ChatTestNotFoundError."""
        try:
            return ChatTest.objects.get(pk=test_id)
        except ChatTest.DoesNotExist as error:
            raise ChatTestNotFoundError("Test not found.") from error

    def tests_to_run(self, payload):
        """Return the tests named by the payload's `test_ids`, or every test when it is absent."""
        test_ids = payload.get("test_ids")
        if test_ids is None:
            return list(self.__with_authors())
        return self.__get_many(self.__valid_ids(test_ids))

    def clean_field(self, payload, field):
        """Return one payload field trimmed; raise ChatTestValidationError if empty or too long."""
        label, max_length = self.__FIELDS[field]
        return self.__clean_text(payload.get(field), label, max_length)

    def __validated(self, payload):
        return {field: self.clean_field(payload, field) for field in self.__FIELDS}

    @staticmethod
    def __clean_text(value, label, max_length):
        if not isinstance(value, str) or not value.strip():
            raise ChatTestValidationError(f"{label} must not be empty.")
        if len(value.strip()) > max_length:
            raise ChatTestValidationError(f"{label} exceeds the {max_length} character limit.")
        return value.strip()

    @staticmethod
    def __valid_ids(test_ids):
        if not isinstance(test_ids, list) or not test_ids:
            raise ChatTestValidationError("test_ids must be a non-empty list.")
        if not all(JsonRequestReader.is_positive_integer(test_id) for test_id in test_ids):
            raise ChatTestValidationError("Each test ID must be a positive integer.")
        return list(dict.fromkeys(test_ids))

    @staticmethod
    def __with_authors():
        # Loads each creator in the same query, since every row shows its author.
        return ChatTest.objects.select_related("created_by")

    @classmethod
    def __get_many(cls, test_ids):
        by_id = cls.__with_authors().in_bulk(test_ids)
        missing = [test_id for test_id in test_ids if test_id not in by_id]
        if missing:
            raise ChatTestNotFoundError(f"Tests not found: {', '.join(map(str, missing))}.")
        return [by_id[test_id] for test_id in test_ids]
