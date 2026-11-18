from django.test import TestCase

from documents.errors import DocumentIngestionError, DuplicateDocumentError
from documents.models import Document, Fragment, WebDocument
from documents.services.web_ingestion_service import WebIngestionService
from documents.tests.ingestion_support import ARTICLE_HTML, StubPageFetcher
from documents.tests.support import ConstantEmbedder, FailingEmbedder

URL = "https://www.fema.gov/assistance/housing"


class WebIngestionServiceTests(TestCase):
    def test_adds_page_text_as_searchable_document(self):
        row = self.__service(StubPageFetcher(ARTICLE_HTML)).add(URL)

        document = WebDocument.objects.get()
        self.assertEqual(row.id, document.pk)
        self.assertEqual(row.type_label, "Web page")
        self.assertEqual(document.title, "Disaster Housing Help")
        self.assertEqual(document.source_url, URL)
        self.assertIn("FEMA can pay for a hotel", document.text)
        self.assertNotIn("trackVisitor", document.text)
        self.assertNotIn("Copyright notice", document.text)
        self.assertEqual(document.fragments.count(), row.passage_count)
        self.assertGreater(row.passage_count, 0)

    def test_typed_title_is_used(self):
        self.__service(StubPageFetcher(ARTICLE_HTML)).add(URL, title="Housing page")

        self.assertEqual(WebDocument.objects.get().title, "Housing page")

    def test_page_without_title_uses_site_name(self):
        self.__service(StubPageFetcher("<p>Some text.</p>")).add(URL)

        self.assertEqual(WebDocument.objects.get().title, "www.fema.gov")

    def test_same_address_twice_is_refused_without_downloading_again(self):
        self.__service(StubPageFetcher(ARTICLE_HTML)).add(URL)
        fetcher = StubPageFetcher(ARTICLE_HTML)

        with self.assertRaisesMessage(DuplicateDocumentError, "already added as 'Disaster Housing Help'"):
            self.__service(fetcher).add("HTTPS://WWW.FEMA.GOV/assistance/housing#apply")

        self.assertEqual(fetcher.fetched, [])
        self.assertEqual(WebDocument.objects.count(), 1)

    def test_page_without_readable_text_saves_nothing(self):
        fetcher = StubPageFetcher("<html><body><script>app()</script></body></html>")

        with self.assertRaisesMessage(DocumentIngestionError, "No readable text was found on the page"):
            self.__service(fetcher).add(URL)

        self.assertFalse(Document.objects.exists())

    def test_download_failure_saves_nothing_and_explains_why(self):
        fetcher = StubPageFetcher(error="The site took too long to respond")

        with self.assertRaisesMessage(
            DocumentIngestionError,
            f"'{URL}' could not be added: The site took too long to respond. Nothing was saved.",
        ):
            self.__service(fetcher).add(URL)

        self.assertFalse(Document.objects.exists())

    def test_embedding_failure_saves_nothing(self):
        service = WebIngestionService(fetcher=StubPageFetcher(ARTICLE_HTML), embedder=FailingEmbedder())

        with self.assertLogs("documents.services.document_ingestor", "ERROR"):
            with self.assertRaisesMessage(DocumentIngestionError, "could not be prepared for search"):
                service.add(URL)

        self.assertFalse(Document.objects.exists())
        self.assertFalse(Fragment.objects.exists())

    @staticmethod
    def __service(fetcher):
        return WebIngestionService(fetcher=fetcher, embedder=ConstantEmbedder())
