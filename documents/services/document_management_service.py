import logging

from django.db import transaction
from django.db.models import Count

from documents.errors import DocumentIngestionError, DocumentNotFoundError
from documents.models import Document, TextDocument
from documents.services.document_row import DocumentRow
from documents.services.vector_db import VectorDB

logger = logging.getLogger(__name__)


class DocumentManagementService:
    """Coordinate the developer workflows for viewing and managing documents."""

    __UNKNOWN_TYPE_LABEL = "Unknown"
    __NOT_FOUND_MESSAGE = "That document no longer exists. It may have been deleted already."

    def __init__(self, embedder=None):
        self.__embedder = embedder

    def list_documents(self):
        """Return every reference document as a table row, ordered by title."""
        documents = self.__reference_documents().annotate(passage_total=Count("fragments"))
        return [self.__to_row(document) for document in documents.order_by("title", "id")]

    def add_text_document(self, title, text, citable=True):
        """Save a text document and prepare it for search, saving nothing if either step fails."""
        try:
            with transaction.atomic():
                document = TextDocument.objects.create(title=title, text=text, citable=citable)
                VectorDB.ingest_document(document, embedder=self.__embedder)
        except (ValueError, RuntimeError) as error:
            logger.error("Could not ingest document '%s': %s", title, error)
            raise DocumentIngestionError(
                f"'{title}' could not be prepared for search: {self.__reason(error)}. "
                "Nothing was saved."
            ) from error
        return self.__to_row(self.__with_passage_total(document.pk))

    def reindex_document(self, document_id):
        """Rebuild a document's passages from its saved text, keeping the old ones on failure."""
        document = self.__get_document(document_id)
        try:
            VectorDB.ingest_document(document, embedder=self.__embedder)
        except (ValueError, RuntimeError) as error:
            logger.error("Could not re-index document %s: %s", document_id, error)
            raise DocumentIngestionError(
                f"'{document.title}' could not be re-indexed: {self.__reason(error)}. "
                "Its existing passages were not changed."
            ) from error
        return self.__to_row(self.__with_passage_total(document.pk))

    def delete_document(self, document_id):
        """Delete a document and its passages, returning the deleted document's title."""
        document = self.__get_document(document_id)
        title = document.title
        document.delete()
        logger.info("Deleted document %s (%s).", document_id, title)
        return title

    @staticmethod
    def __reference_documents():
        # Chat memories are private facts about one user, not part of the shared dataset.
        return Document.objects.filter(memorydocument__isnull=True)

    def __get_document(self, document_id):
        try:
            return self.__reference_documents().get(pk=document_id)
        except Document.DoesNotExist as error:
            raise DocumentNotFoundError(self.__NOT_FOUND_MESSAGE) from error

    def __with_passage_total(self, document_id):
        return self.__reference_documents().annotate(passage_total=Count("fragments")).get(
            pk=document_id
        )

    @staticmethod
    def __reason(error):
        return str(error).strip().rstrip(".") or "an unknown error occurred"

    def __to_row(self, document):
        return DocumentRow(
            id=document.pk,
            title=document.title,
            type_label=self.__type_label(document),
            citable=document.citable,
            passage_count=document.passage_total,
            created_at=document.created_at,
        )

    def __type_label(self, document):
        try:
            return document.doc_type_label()
        except NotImplementedError:
            logger.warning("Document %s has no specific document type.", document.pk)
            return self.__UNKNOWN_TYPE_LABEL
