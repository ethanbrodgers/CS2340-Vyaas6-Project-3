import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from documents.models import Document, Fragment, PdfDocument, TextDocument, WebDocument
from documents.services.document_management_service import DocumentManagementService
from documents.services.rag_docs_loader import RagDocsLoader
from documents.tests.support import ConstantEmbedder

URL = "https://www.fema.gov/assistance"


def save_pdf_document(title="FEMA Guide", text="Guide text.", filename="guide.pdf"):
    """Save a PDF document row without going through ingestion."""
    return PdfDocument.objects.create(
        title=title, text=text, original_filename=filename, content_hash="a" * 64
    )


def save_web_document(title="FEMA Help", text="Page text.", url=URL):
    """Save a web page document row without going through ingestion."""
    return WebDocument.objects.create(title=title, text=text, source_url=url)


class PdfAndWebDocumentModelTests(TestCase):
    def test_type_labels_are_found_through_plain_document_rows(self):
        pdf = save_pdf_document()
        web = save_web_document()

        self.assertEqual(Document.objects.get(pk=pdf.pk).doc_type_label(), "PDF")
        self.assertEqual(Document.objects.get(pk=web.pk).doc_type_label(), "Web page")
        self.assertEqual(TextDocument.objects.get(pk=pdf.pk).get_view_link(), reverse("documents:text", args=[pdf.pk]))

    def test_new_types_are_cited_and_not_memories(self):
        pdf = Document.objects.get(pk=save_pdf_document().pk)

        self.assertFalse(pdf.is_memory())
        self.assertTrue(pdf.available_to(get_user_model()(username="anyone")))

    def test_whitespace_is_cleaned_like_other_text_documents(self):
        document = save_pdf_document(text="  Line one.  \n\n\n\nLine two.\n")

        self.assertEqual(document.text, "Line one.\n\nLine two.")

    def test_get_viewable_returns_specific_type(self):
        web = save_web_document()

        viewable = TextDocument.get_viewable(web.pk, None)

        self.assertIsInstance(viewable, WebDocument)
        self.assertEqual(viewable.source_url, URL)

    def test_deleting_through_document_list_removes_every_part(self):
        pdf = save_pdf_document()
        Fragment.objects.create(document=pdf, content="Guide text.", vectorization=[1.0, 0.0])

        DocumentManagementService().delete_document(pdf.pk)

        self.assertFalse(PdfDocument.objects.exists())
        self.assertFalse(TextDocument.objects.exists())
        self.assertFalse(Fragment.objects.exists())

    def test_document_list_shows_each_type(self):
        save_pdf_document(title="A PDF")
        save_web_document(title="B Page")
        TextDocument.objects.create(title="C Text", text="Text.")

        labels = [row.type_label for row in DocumentManagementService().list_documents()]

        self.assertEqual(labels, ["PDF", "Web page", "Text"])

    def test_normalize_url_ignores_case_fragment_and_default_port(self):
        cases = {
            "HTTPS://WWW.Fema.GOV:443/Path?q=1#top": "https://www.fema.gov/Path?q=1",
            "http://fema.gov": "http://fema.gov/",
            "http://fema.gov:8080/a": "http://fema.gov:8080/a",
            " https://fema.gov/a ": "https://fema.gov/a",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(WebDocument.normalize_url(url), expected)


class LoadRagdocsAlongsidePdfAndWebTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "guide.txt").write_text("Text version.", encoding="utf-8")

    def test_loader_leaves_pdf_with_same_title_unchanged(self):
        pdf = save_pdf_document(title="guide", text="PDF version.")

        RagDocsLoader(embedder=ConstantEmbedder()).load(self.folder)

        pdf.refresh_from_db()
        self.assertEqual(pdf.text, "PDF version.")
        self.assertEqual(TextDocument.plain_documents().get(title="guide").text, "Text version.")

    def test_loader_updates_text_document_when_pdf_shares_its_title(self):
        RagDocsLoader(embedder=ConstantEmbedder()).load(self.folder)
        save_pdf_document(title="guide", text="PDF version.")
        (self.folder / "guide.txt").write_text("Updated text.", encoding="utf-8")

        RagDocsLoader(embedder=ConstantEmbedder()).load(self.folder)

        self.assertEqual(TextDocument.plain_documents().get(title="guide").text, "Updated text.")
        self.assertEqual(PdfDocument.objects.get().text, "PDF version.")

    def test_plain_documents_leaves_out_pdfs_and_web_pages(self):
        save_pdf_document(title="A PDF")
        save_web_document(title="B Page")
        TextDocument.objects.create(title="C Text", text="Text.")

        titles = list(TextDocument.plain_documents().values_list("title", flat=True))

        self.assertEqual(titles, ["C Text"])


class SourceLineOnTextPageTests(TestCase):
    def test_web_page_shows_link_to_source(self):
        document = save_web_document()

        response = self.client.get(reverse("documents:text", args=[document.pk]))

        self.assertContains(response, "Document type: Web page")
        self.assertContains(
            response,
            f'Source: <a href="{URL}" target="_blank" rel="noopener noreferrer">{URL}</a>',
            html=True,
        )

    def test_pdf_shows_original_file_name(self):
        document = save_pdf_document(filename="fema-guide.pdf")

        response = self.client.get(reverse("documents:text", args=[document.pk]))

        self.assertContains(response, "Document type: PDF")
        self.assertContains(response, "Original file: fema-guide.pdf")

    def test_text_document_has_no_source_line(self):
        document = TextDocument.objects.create(title="Notes", text="Text.")

        response = self.client.get(reverse("documents:text", args=[document.pk]))

        self.assertNotContains(response, "Source:")
        self.assertNotContains(response, "Original file:")
