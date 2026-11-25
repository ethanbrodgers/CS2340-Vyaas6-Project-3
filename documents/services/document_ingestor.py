import logging

from django.db import DatabaseError, transaction

from documents.errors import DocumentIngestionError
from documents.services.vector_db import VectorDB

logger = logging.getLogger(__name__)


class DocumentIngestor:
    """Save a document and prepare it for search as one all-or-nothing step."""

    __KEPT_MESSAGE = "Its existing text and passages were not changed."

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
            raise self.__failure(title, error, "Nothing was saved.") from error
        return document

    def replace_text(self, document, text):
        """Save new text for an existing document and rebuild its passages.

        If any step fails, the old text and passages are kept and DocumentIngestionError is raised.
        """
        old_text = document.text
        try:
            with transaction.atomic():
                document.text = text
                document.save(update_fields=["text"])
                VectorDB.ingest_document(document, embedder=self.__embedder)
        except (ValueError, RuntimeError, DatabaseError) as error:
            document.text = old_text
            raise self.__failure(document.title, error, self.__KEPT_MESSAGE) from error
        return document

    @staticmethod
    def __failure(title, error, outcome):
        logger.error("Could not ingest document '%s': %s", title, error)
        return DocumentIngestionError(
            f"'{title}' could not be prepared for search: "
            f"{DocumentIngestionError.reason(error)}. {outcome}"
        )
