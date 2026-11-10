# Loads JSON objects from language model replies, which may wrap them in a markdown fence.
import json


class JsonResponseParser:
    """Parse a language model's JSON reply, raising the caller's error type when it is invalid."""

    def __init__(self, error_class, label):
        self.__error_class = error_class
        self.__label = label

    def parse(self, response):
        """Return the decoded JSON value from the response text."""
        if not isinstance(response, str) or not response.strip():
            raise self.__error_class(f"{self.__label} response must be JSON text.")
        try:
            return json.loads(self.__strip_fence(response))
        except json.JSONDecodeError as error:
            raise self.__error_class(f"{self.__label} response was not valid JSON.") from error

    @staticmethod
    def __strip_fence(response):
        text = response.strip()
        if not text.startswith("```"):
            return text
        lines = text.splitlines()[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        return "\n".join(lines).strip()
