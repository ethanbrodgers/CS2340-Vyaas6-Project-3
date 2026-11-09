# Defines the contract the chat workflow uses to search reference documents.
from abc import ABC, abstractmethod


class DocumentRetrievalError(RuntimeError):
    """Raised when document search cannot run."""


class DocumentRetrieverInterface(ABC):
    """Find the document fragments most relevant to a user's question."""

    @abstractmethod
    def retrieve(self, prompt: str, user) -> list:
        """Return the closest fragments the user may see, best match first."""
