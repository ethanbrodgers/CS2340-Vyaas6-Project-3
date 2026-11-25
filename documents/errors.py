# Defines the errors raised by document management workflows.


class DocumentNotFoundError(Exception):
    """Raised when a requested document does not exist."""


class DocumentIngestionError(Exception):
    """Raised when a document cannot be prepared for search."""

    @staticmethod
    def reason(error):
        """Return an error's message as a phrase that can sit inside a sentence."""
        return str(error).strip().rstrip(".") or "an unknown error occurred"


class DuplicateDocumentError(DocumentIngestionError):
    """Raised when the same PDF or web page has already been added."""


class DocumentExtractionError(Exception):
    """Raised when readable text cannot be taken from a PDF or web page."""


class KnowledgeBaseBusyError(Exception):
    """Raised when a clear or reload is requested while another one is still running."""
