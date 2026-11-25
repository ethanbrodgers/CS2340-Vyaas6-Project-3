from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.models import UserProfile
from chatbot.models import Chat, ChatMessage, Citation
from documents.errors import DocumentExtractionError, KnowledgeBaseBusyError
from documents.interfaces.page_fetcher_interface import FetchedPage, PageFetcherInterface
from documents.models import Document, Fragment, MemoryDocument, PdfDocument, TextDocument, WebDocument
from documents.services.knowledge_base_service import KnowledgeBaseService
from documents.services.web_ingestion_service import WebIngestionService
from documents.tests.ingestion_support import ARTICLE_HTML, StubPageFetcher
from documents.tests.support import (
    ConstantEmbedder,
    FailingEmbedder,
    save_memory_document,
    save_text_document,
)

URL = "https://www.fema.gov/assistance/housing"
OTHER_URL = "https://www.hud.gov/disaster"


def save_web_document(title, text, source_url=URL):
    """Save a web page document with one passage, as if it had been added earlier."""
    document = WebDocument.objects.create(title=title, text=text, source_url=source_url)
    add_passage(document, "Old passage")
    return document


def save_pdf_document(title="Claims Handbook", filename="claims-handbook.pdf"):
    """Save a PDF document with one passage."""
    document = PdfDocument.objects.create(
        title=title, text="PDF text.", original_filename=filename, content_hash=title.ljust(64, "0")
    )
    add_passage(document, "PDF passage")
    return document


def add_passage(document, content):
    """Store one passage with a small vector for the document."""
    return Fragment.objects.create(document=document, content=content, vectorization=[1.0, 0.0])


class PageByAddressFetcher(PageFetcherInterface):
    """Returns prepared HTML for some addresses and fails for the rest."""

    def __init__(self, pages):
        self.pages = pages
        self.fetched = []

    def fetch(self, url):
        """Return the page prepared for this address, or fail like an unreachable site."""
        self.fetched.append(url)
        if url not in self.pages:
            raise DocumentExtractionError("Could not connect to the site")
        return FetchedPage(url=url, html=self.pages[url])


def knowledge_base(fetcher, embedder=None):
    """Return the service wired to a test fetcher and embedder, with no network access."""
    web = WebIngestionService(fetcher=fetcher, embedder=embedder or ConstantEmbedder())
    return KnowledgeBaseService(web_ingestion=web)


class KnowledgeBaseClearTests(TestCase):
    def test_clear_deletes_every_reference_document_and_passage(self):
        add_passage(save_text_document("Guide", "Text."), "Guide passage")
        save_pdf_document()
        save_web_document("Housing", "Old text.")

        count = knowledge_base(StubPageFetcher()).clear()

        self.assertEqual(count, 3)
        self.assertFalse(Document.reference_documents().exists())
        self.assertFalse(TextDocument.objects.exists())
        self.assertFalse(Fragment.objects.exists())

    def test_clear_keeps_chat_memories_and_their_passages(self):
        memory = save_memory_document("Lives in Sacramento")
        add_passage(memory, "Lives in Sacramento")
        save_text_document("Guide", "Text.")

        knowledge_base(StubPageFetcher()).clear()

        self.assertTrue(MemoryDocument.objects.filter(pk=memory.pk).exists())
        self.assertEqual(memory.fragments.count(), 1)

    def test_clear_keeps_accounts_chats_and_citation_titles(self):
        user = get_user_model().objects.create_user(username="admin-user", password="x")
        UserProfile.objects.create(user=user, role=UserProfile.ADMINISTRATOR)
        document = save_text_document("Guide", "Text.")
        chat = Chat.objects.create(user=user)
        message = ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.ASSISTANT, content="See [1].")
        Citation.objects.create(message=message, number=1, document=document, title="Guide")

        knowledge_base(StubPageFetcher()).clear()

        citation = Citation.objects.get()
        self.assertIsNone(citation.document)
        self.assertEqual(citation.title, "Guide")
        self.assertTrue(ChatMessage.objects.filter(pk=message.pk).exists())
        self.assertTrue(UserProfile.objects.filter(user=user).exists())

    def test_clear_with_empty_knowledge_base_deletes_nothing(self):
        self.assertEqual(knowledge_base(StubPageFetcher()).clear(), 0)


class KnowledgeBaseReloadTests(TestCase):
    def test_reload_replaces_web_page_text_and_passages_without_duplicates(self):
        document = save_web_document("Typed title", "Outdated text.")
        fetcher = StubPageFetcher(ARTICLE_HTML)

        report = knowledge_base(fetcher).reload_web_documents()

        document.refresh_from_db()
        self.assertEqual((report.total, report.reloaded, report.failures), (1, 1, []))
        self.assertEqual(fetcher.fetched, [URL])
        self.assertIn("FEMA can pay for a hotel", document.text)
        self.assertEqual(document.title, "Typed title")
        self.assertEqual(WebDocument.objects.count(), 1)
        self.assertFalse(document.fragments.filter(content="Old passage").exists())
        self.assertGreater(document.fragments.count(), 0)

    def test_reload_only_downloads_web_pages(self):
        text_document = save_text_document("Guide", "Plain text.")
        pdf_document = save_pdf_document()
        save_web_document("Housing", "Old text.")
        fetcher = StubPageFetcher(ARTICLE_HTML)

        report = knowledge_base(fetcher).reload_web_documents()

        self.assertEqual(fetcher.fetched, [URL])
        self.assertEqual(report.total, 1)
        text_document.refresh_from_db()
        self.assertEqual(text_document.text, "Plain text.")
        self.assertEqual(pdf_document.fragments.get().content, "PDF passage")

    def test_failed_download_keeps_that_page_and_reloads_the_others(self):
        failing = save_web_document("Housing", "Old housing text.", source_url=URL)
        working = save_web_document("HUD", "Old HUD text.", source_url=OTHER_URL)

        report = knowledge_base(PageByAddressFetcher({OTHER_URL: ARTICLE_HTML})).reload_web_documents()

        failing.refresh_from_db()
        working.refresh_from_db()
        self.assertEqual((report.total, report.reloaded), (2, 1))
        self.assertEqual(
            report.failures,
            [
                f"'Housing' ({URL}) could not be reloaded: Could not connect to the site. "
                "Its existing text and passages were not changed."
            ],
        )
        self.assertEqual(failing.text, "Old housing text.")
        self.assertEqual(failing.fragments.get().content, "Old passage")
        self.assertIn("FEMA can pay for a hotel", working.text)

    def test_failed_embedding_keeps_existing_text_and_passages(self):
        document = save_web_document("Housing", "Old housing text.")

        with self.assertLogs("documents.services.document_ingestor", "ERROR"):
            report = knowledge_base(StubPageFetcher(ARTICLE_HTML), FailingEmbedder()).reload_web_documents()

        document.refresh_from_db()
        self.assertEqual(report.reloaded, 0)
        self.assertIn("Its existing text and passages were not changed.", report.failures[0])
        self.assertEqual(document.text, "Old housing text.")
        self.assertEqual(document.fragments.get().content, "Old passage")

    def test_page_without_readable_text_is_reported_and_kept(self):
        document = save_web_document("Housing", "Old housing text.")

        report = knowledge_base(StubPageFetcher("<html><body></body></html>")).reload_web_documents()

        document.refresh_from_db()
        self.assertIn("No readable text was found on the page", report.failures[0])
        self.assertEqual(document.text, "Old housing text.")

    def test_reload_without_web_pages_reports_nothing_to_do(self):
        save_text_document("Guide", "Text.")

        report = knowledge_base(StubPageFetcher(ARTICLE_HTML)).reload_web_documents()

        self.assertEqual(report.summary(), "There are no web page documents to reload.")


class KnowledgeBaseBusyTests(TestCase):
    def test_second_operation_is_refused_while_one_is_running(self):
        save_web_document("Housing", "Old text.")
        attempts = []

        class ClearingDuringReload(StubPageFetcher):
            def fetch(self, url):
                try:
                    knowledge_base(StubPageFetcher()).clear()
                except KnowledgeBaseBusyError as error:
                    attempts.append(str(error))
                return super().fetch(url)

        knowledge_base(ClearingDuringReload(ARTICLE_HTML)).reload_web_documents()

        self.assertEqual(len(attempts), 1)
        self.assertIn("still running", attempts[0])
        self.assertTrue(WebDocument.objects.exists())

    def test_lock_is_released_after_an_operation_finishes(self):
        knowledge_base(StubPageFetcher()).clear()

        self.assertEqual(knowledge_base(StubPageFetcher()).clear(), 0)
