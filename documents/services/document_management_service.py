import logging

from django.db.models import Count, F

from documents.errors import DocumentIngestionError, DocumentNotFoundError
from documents.models import Document, TextDocument
from documents.services.document_ingestor import DocumentIngestor
from documents.services.document_row import DocumentRow
from documents.services.vector_db import VectorDB

logger = logging.getLogger(__name__)


class DocumentManagementService:
    """Coordinate the developer workflows for viewing and managing documents."""

    __UNKNOWN_TYPE_LABEL = "Unknown"
    __NOT_FOUND_MESSAGE = "That document no longer exists. It may have been deleted already."

    def __init__(self, embedder=None):
        self.__embedder = embedder

    def list_documents(self, filters=None):
        """Return the reference documents as table rows ordered by title, narrowed by any filters."""
        documents = self.__annotated()
        if filters is not None:
            documents = filters.apply(documents)
        return [self.__to_row(document) for document in documents.order_by("title", "id")]

    def count_documents(self):
        """Return how many reference documents there are, ignoring any filters."""
        return Document.reference_documents().count()

    def add_text_document(self, title, text):
        """Save a text document and prepare it for search, saving nothing if either step fails."""
        document = DocumentIngestor(self.__embedder).create(TextDocument, title=title, text=text)
        return self.row_for(document.pk)

    def row_for(self, document_id):
        """Return the table row for one reference document."""
        return self.__to_row(self.__with_passage_total(document_id))

    def reindex_document(self, document_id):
        """Rebuild a document's passages from its saved text, keeping the old ones on failure."""
        document = self.__get_document(document_id)
        try:
            VectorDB.ingest_document(document, embedder=self.__embedder)
        except (ValueError, RuntimeError) as error:
            logger.error("Could not re-index document %s: %s", document_id, error)
            raise DocumentIngestionError(
                f"'{document.title}' could not be re-indexed: "
                f"{DocumentIngestionError.reason(error)}. Its existing passages were not changed."
            ) from error
        return self.row_for(document.pk)

    def delete_document(self, document_id):
        """Delete a document and its passages, returning the deleted document's title."""
        document = self.__get_document(document_id)
        title = document.title
        document.delete()
        logger.info("Deleted document %s (%s).", document_id, title)
        return title

    def __get_document(self, document_id):
        try:
            return Document.reference_documents().get(pk=document_id)
        except Document.DoesNotExist as error:
            raise DocumentNotFoundError(self.__NOT_FOUND_MESSAGE) from error

    def __with_passage_total(self, document_id):
        return self.__annotated().get(pk=document_id)

    @staticmethod
    def __annotated():
        # Deferring the large text column keeps it out of the GROUP BY, which is very slow otherwise.
        return (
            Document.reference_documents()
            .defer("text")
            .annotate(
                passage_total=Count("fragments"),
                pdf_filename=F("textdocument__pdfdocument__original_filename"),
                web_url=F("textdocument__webdocument__source_url"),
            )
        )

    def __to_row(self, document):
        return DocumentRow(
            id=document.pk,
            title=document.title,
            type_label=self.__type_label(document),
            passage_count=document.passage_total,
            created_at=document.created_at,
            source=document.web_url or document.pdf_filename or "",
        )

    def __type_label(self, document):
        try:
            return document.doc_type_label()
        except NotImplementedError:
            logger.warning("Document %s has no specific document type.", document.pk)
            return self.__UNKNOWN_TYPE_LABEL
