import logging
from urllib.parse import urlsplit

from django.db import IntegrityError

from documents.errors import DocumentExtractionError, DocumentIngestionError, DuplicateDocumentError
from documents.models import WebDocument
from documents.services.document_ingestor import DocumentIngestor
from documents.services.document_management_service import DocumentManagementService
from documents.services.html_text_extractor import HtmlTextExtractor
from documents.services.requests_page_fetcher import RequestsPageFetcher

logger = logging.getLogger(__name__)


class WebIngestionService:
    """Add a public web page as a searchable document: check for a duplicate, download it, keep its text, and ingest it."""

    MAX_TITLE_LENGTH = 255

    def __init__(self, fetcher=None, embedder=None):
        self.__fetcher = fetcher or RequestsPageFetcher()
        self.__embedder = embedder

    def add(self, url, title=""):
        """Add the page and return its table row, or raise DocumentIngestionError with the reason."""
        source_url = WebDocument.normalize_url(url)
        self.__check_not_added(source_url)
        page = self.__extract(source_url, f"'{source_url}' could not be added", "Nothing was saved.")
        try:
            document = DocumentIngestor(self.__embedder).create(
                WebDocument,
                title=self.__title(title, page.title, source_url),
                text=page.text,
                source_url=source_url,
            )
        except IntegrityError as error:
            # Another request saved the same address between the check above and this save.
            raise DuplicateDocumentError("This web page was already added.") from error
        logger.info("Added web page document %s from %s.", document.pk, source_url)
        return DocumentManagementService(self.__embedder).row_for(document.pk)

    def refresh(self, document):
        """Download a saved web page again and replace its text and passages.

        The title is kept. If the download or ingestion fails, the document is left unchanged
        and DocumentIngestionError is raised with the reason.
        """
        page = self.__extract(
            document.source_url,
            f"'{document.title}' ({document.source_url}) could not be reloaded",
            "Its existing text and passages were not changed.",
        )
        DocumentIngestor(self.__embedder).replace_text(document, page.text)
        logger.info("Reloaded web page document %s from %s.", document.pk, document.source_url)
        return document

    @staticmethod
    def __check_not_added(source_url):
        existing = WebDocument.objects.filter(source_url=source_url).first()
        if existing is not None:
            raise DuplicateDocumentError(f"This web page was already added as '{existing.title}'.")

    def __extract(self, source_url, failure_lead, outcome):
        try:
            fetched = self.__fetcher.fetch(source_url)
            page = HtmlTextExtractor().extract(fetched.html)
            if not page.text.strip():
                raise DocumentExtractionError("No readable text was found on the page")
        except DocumentExtractionError as error:
            raise DocumentIngestionError(
                f"{failure_lead}: {DocumentIngestionError.reason(error)}. {outcome}"
            ) from error
        return page

    def __title(self, typed_title, page_title, source_url):
        title = typed_title or page_title or urlsplit(source_url).hostname or source_url
        return title[: self.MAX_TITLE_LENGTH]
