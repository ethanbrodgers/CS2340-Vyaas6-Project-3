import logging
import threading
from contextlib import contextmanager

from django.db import transaction

from documents.errors import DocumentIngestionError, KnowledgeBaseBusyError
from documents.models import Document, WebDocument
from documents.services.fragment_index import FragmentIndex
from documents.services.reload_report import ReloadReport
from documents.services.web_ingestion_service import WebIngestionService

logger = logging.getLogger(__name__)


class KnowledgeBaseService:
    """Clear or reload the whole knowledge base, one operation at a time."""

    # Shared by every instance so two requests in this server process cannot overlap.
    __running = threading.Lock()
    __BUSY_MESSAGE = (
        "Another knowledge base clear or reload is still running. "
        "Wait for it to finish, then try again."
    )

    def __init__(self, web_ingestion=None):
        self.__web_ingestion = web_ingestion or WebIngestionService()

    def clear(self):
        """Delete every reference document and its passages, and return how many were deleted.

        Chat memories, chats, and accounts are kept. Chat citations keep their titles.
        """
        with self.__exclusive():
            with transaction.atomic():
                documents = Document.reference_documents()
                count = documents.count()
                documents.delete()
            FragmentIndex.get_shared().invalidate()
        logger.info("Cleared the knowledge base (%s documents).", count)
        return count

    def reload_web_documents(self):
        """Download every web page document again and rebuild its passages.

        A page that fails keeps its existing text and passages; the others still reload.
        """
        with self.__exclusive():
            documents = list(WebDocument.objects.order_by("title", "id"))
            report = ReloadReport(total=len(documents))
            for document in documents:
                self.__reload_one(document, report)
        logger.info("Reloaded %s of %s web page documents.", report.reloaded, report.total)
        return report

    def __reload_one(self, document, report):
        try:
            self.__web_ingestion.refresh(document)
        except DocumentIngestionError as error:
            logger.warning("Could not reload web page document %s: %s", document.pk, error)
            report.failures.append(str(error))
        else:
            report.reloaded += 1

    @contextmanager
    def __exclusive(self):
        if not self.__running.acquire(blocking=False):
            raise KnowledgeBaseBusyError(self.__BUSY_MESSAGE)
        try:
            yield
        finally:
            self.__running.release()
