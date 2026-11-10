# Adapts the documents app's vector search to the chat retriever interface.
import logging

from chatbot.interfaces.document_retriever_interface import (
    DocumentRetrievalError,
    DocumentRetrieverInterface,
)
from documents.services.vector_db import VectorDB

logger = logging.getLogger(__name__)


class VectorDBRetriever(DocumentRetrieverInterface):
    """Search stored fragments with VectorDB."""

    def __init__(self, embedder=None):
        self.__embedder = embedder

    def retrieve(self, prompt, user):
        """Return VectorDB's closest fragments, or raise DocumentRetrievalError."""
        try:
            return VectorDB.retrieve_fragments(prompt, user, embedder=self.__embedder)
        except Exception as error:
            logger.exception("Document search failed.")
            raise DocumentRetrievalError("Document search failed.") from error
