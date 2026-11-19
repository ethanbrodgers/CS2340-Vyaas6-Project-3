# Reads a JSON object from an HTTP request body, raising the caller's error type when it is invalid.
import json


class JsonRequestReader:
    """Check a request's content type and decode its body as a JSON object.

    The error class is called with a message and a `status` keyword, so callers can
    turn the error straight into a JSON response.
    """

    def __init__(self, error_class):
        self.__error_class = error_class

    def read(self, request):
        """Return the request body as a dict."""
        if request.content_type != "application/json":
            raise self.__error_class("Content-Type must be application/json.", status=415)
        try:
            payload = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise self.__error_class("Request body must contain valid JSON.", status=400) from error
        if not isinstance(payload, dict):
            raise self.__error_class("Request body must be a JSON object.", status=400)
        return payload

    @staticmethod
    def is_positive_integer(value):
        """Return True for a JSON whole number of at least 1 (true and false don't count)."""
        # bool is a subclass of int in Python, so reject it explicitly.
        return isinstance(value, int) and not isinstance(value, bool) and value >= 1
