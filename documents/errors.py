# Defines the errors raised by document management workflows.


class DocumentNotFoundError(Exception):
    """Raised when a requested document does not exist."""


class DocumentIngestionError(Exception):
    """Raised when a document cannot be prepared for search."""
