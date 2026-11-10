# Defines the errors the chatbot raises for requests, conversations, and memory.


class ChatValidationError(Exception):
    """Raised when a chat request or message is invalid."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class ChatNotFoundError(Exception):
    """Raised when a conversation is missing or belongs to another owner."""


class ChatMemoryError(Exception):
    """Raised when a memory response cannot be saved."""
