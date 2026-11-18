import logging

from django.db import transaction

from documents.errors import DocumentIngestionError
from documents.services.vector_db import VectorDB

logger = logging.getLogger(__name__)


class DocumentIngestor:
    """Save a new document and prepare it for search as one all-or-nothing step."""

    def __init__(self, embedder=None):
        self.__embedder = embedder

    def create(self, document_class, **fields):
        """Create a document of the given type, then chunk, embed, and store its passages.

        If any step fails, nothing is saved and DocumentIngestionError is raised.
        """
        title = fields.get("title", "")
        try:
            with transaction.atomic():
                document = document_class.objects.create(**fields)
                VectorDB.ingest_document(document, embedder=self.__embedder)
        except (ValueError, RuntimeError) as error:
            logger.error("Could not ingest document '%s': %s", title, error)
            raise DocumentIngestionError(
                f"'{title}' could not be prepared for search: "
                f"{DocumentIngestionError.reason(error)}. Nothing was saved."
            ) from error
        return document
