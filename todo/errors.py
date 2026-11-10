# Errors raised by todo list workflows.


class TodoError(Exception):
    """Base error for todo list workflows."""


class TodoExtractionError(TodoError):
    """Raised when todo lists cannot be read from a language model response."""


class TodoNotFoundError(TodoError):
    """Raised when a todo list or item does not exist for the requesting user."""
