# Errors raised by the stored chatbot test workflows.


class ChatTestValidationError(Exception):
    """Raised when a test or run request is invalid."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class ChatTestNotFoundError(Exception):
    """Raised when one or more requested tests do not exist."""


class ChatTestGenerationError(Exception):
    """Raised when the assistant cannot draft an answer for a test question."""
