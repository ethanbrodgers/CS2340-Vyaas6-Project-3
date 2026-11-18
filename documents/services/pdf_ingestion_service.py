import hashlib
import logging
from pathlib import Path

from django.db import IntegrityError

from documents.errors import DocumentExtractionError, DocumentIngestionError, DuplicateDocumentError
from documents.models import PdfDocument
from documents.services.document_ingestor import DocumentIngestor
from documents.services.document_management_service import DocumentManagementService
from documents.services.pypdf_reader import PypdfReader

logger = logging.getLogger(__name__)


class PdfIngestionService:
    """Add an uploaded PDF as a searchable document: check for a duplicate, read its text, and ingest it."""

    MAX_TITLE_LENGTH = 255
    __NO_TEXT_MESSAGE = (
        "No text could be found in it. Scanned PDFs (pictures of pages) are not supported"
    )

    def __init__(self, reader=None, embedder=None):
        self.__reader = reader or PypdfReader()
        self.__embedder = embedder

    def add(self, filename, data, title=""):
        """Add the PDF and return its table row, or raise DocumentIngestionError with the reason."""
        content_hash = hashlib.sha256(data).hexdigest()
        self.__check_not_added(content_hash)
        text = self.__extract(filename, data)
        try:
            document = DocumentIngestor(self.__embedder).create(
                PdfDocument,
                title=title or self.__title_from(filename),
                text=text,
                original_filename=filename[: self.MAX_TITLE_LENGTH],
                content_hash=content_hash,
            )
        except IntegrityError as error:
            # Another request saved the same PDF between the check above and this save.
            raise DuplicateDocumentError("This PDF was already added.") from error
        logger.info("Added PDF document %s from '%s'.", document.pk, filename)
        return DocumentManagementService(self.__embedder).row_for(document.pk)

    @staticmethod
    def __check_not_added(content_hash):
        existing = PdfDocument.objects.filter(content_hash=content_hash).first()
        if existing is not None:
            raise DuplicateDocumentError(f"This PDF was already added as '{existing.title}'.")

    def __extract(self, filename, data):
        try:
            text = self.__reader.extract_text(data)
            if not text.strip():
                raise DocumentExtractionError(self.__NO_TEXT_MESSAGE)
        except DocumentExtractionError as error:
            raise DocumentIngestionError(
                f"'{filename}' could not be read: {DocumentIngestionError.reason(error)}. "
                "Nothing was saved."
            ) from error
        return text

    def __title_from(self, filename):
        return Path(filename).stem[: self.MAX_TITLE_LENGTH] or filename[: self.MAX_TITLE_LENGTH]
