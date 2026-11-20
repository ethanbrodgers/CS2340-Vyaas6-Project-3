# Errors raised by the chat map workflows.


class LocationResolutionError(Exception):
    """Raised when the location answer from the language model cannot be used."""


class ChatLocationNotFoundError(Exception):
    """Raised when a conversation is missing or belongs to another user."""
