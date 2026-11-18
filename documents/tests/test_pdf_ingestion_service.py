import hashlib

from django.test import TestCase

from documents.errors import DocumentIngestionError, DuplicateDocumentError
from documents.models import Document, Fragment, PdfDocument
from documents.services.pdf_ingestion_service import PdfIngestionService
from documents.tests.ingestion_support import blank_pdf, build_pdf
from documents.tests.support import ConstantEmbedder, FailingEmbedder


class PdfIngestionServiceTests(TestCase):
    def test_adds_pdf_as_searchable_document(self):
        data = build_pdf("Find a shelter near you.", "Call 211 for help.")

        row = self.__service().add("shelter-guide.pdf", data)

        document = PdfDocument.objects.get()
        self.assertEqual(row.id, document.pk)
        self.assertEqual(row.type_label, "PDF")
        self.assertEqual(document.title, "shelter-guide")
        self.assertEqual(document.original_filename, "shelter-guide.pdf")
        self.assertEqual(document.content_hash, hashlib.sha256(data).hexdigest())
        self.assertEqual(document.text, "Find a shelter near you.\n\nCall 211 for help.")
        self.assertGreater(row.passage_count, 0)
        self.assertEqual(document.fragments.count(), row.passage_count)

    def test_typed_title_is_used(self):
        self.__service().add("guide.pdf", build_pdf("Text."), title="FEMA Guide")

        self.assertEqual(PdfDocument.objects.get().title, "FEMA Guide")

    def test_same_pdf_twice_is_refused_and_names_existing_document(self):
        data = build_pdf("Text.")
        self.__service().add("guide.pdf", data, title="FEMA Guide")

        with self.assertRaisesMessage(DuplicateDocumentError, "already added as 'FEMA Guide'"):
            self.__service().add("renamed-copy.pdf", data)

        self.assertEqual(PdfDocument.objects.count(), 1)

    def test_duplicate_is_an_ingestion_error_for_the_page(self):
        self.assertTrue(issubclass(DuplicateDocumentError, DocumentIngestionError))

    def test_pdf_without_text_saves_nothing(self):
        with self.assertRaisesMessage(DocumentIngestionError, "'scan.pdf' could not be read: No text"):
            self.__service().add("scan.pdf", blank_pdf())

        self.assertFalse(Document.objects.exists())

    def test_damaged_pdf_saves_nothing(self):
        with self.assertLogs("documents.services.pypdf_reader", "WARNING"):
            with self.assertRaisesMessage(DocumentIngestionError, "Nothing was saved."):
                self.__service().add("broken.pdf", b"%PDF-1.4 broken")

        self.assertFalse(Document.objects.exists())

    def test_embedding_failure_saves_nothing(self):
        service = PdfIngestionService(embedder=FailingEmbedder())

        with self.assertLogs("documents.services.document_ingestor", "ERROR"):
            with self.assertRaisesMessage(DocumentIngestionError, "could not be prepared for search"):
                service.add("guide.pdf", build_pdf("Text."))

        self.assertFalse(Document.objects.exists())
        self.assertFalse(Fragment.objects.exists())

    def test_failed_pdf_can_be_added_again_after_fixing_the_problem(self):
        data = build_pdf("Text.")
        with self.assertLogs("documents.services.document_ingestor", "ERROR"):
            with self.assertRaises(DocumentIngestionError):
                PdfIngestionService(embedder=FailingEmbedder()).add("guide.pdf", data)

        self.__service().add("guide.pdf", data)

        self.assertEqual(PdfDocument.objects.count(), 1)

    @staticmethod
    def __service():
        return PdfIngestionService(embedder=ConstantEmbedder())
