from django.test import SimpleTestCase

from documents.errors import DocumentExtractionError
from documents.services.pypdf_reader import PypdfReader
from documents.tests.ingestion_support import blank_pdf, build_pdf, encrypt_pdf


class PypdfReaderTests(SimpleTestCase):
    def test_extracts_text_with_blank_line_between_pages(self):
        text = PypdfReader().extract_text(build_pdf("Find a shelter.", "Call 211."))

        self.assertEqual(text, "Find a shelter.\n\nCall 211.")

    def test_pdf_without_text_returns_empty_text(self):
        self.assertEqual(PypdfReader().extract_text(blank_pdf()), "")

    def test_damaged_pdf_raises_explicit_error(self):
        with self.assertLogs("documents.services.pypdf_reader", "WARNING"):
            with self.assertRaisesMessage(DocumentExtractionError, "damaged or is not a valid PDF"):
                PypdfReader().extract_text(b"%PDF-1.4 this is not really a PDF")

    def test_password_protected_pdf_raises_explicit_error(self):
        locked = encrypt_pdf(build_pdf("Private."), user_password="secret")

        with self.assertRaisesMessage(DocumentExtractionError, "password-protected"):
            PypdfReader().extract_text(locked)

    def test_pdf_encrypted_without_open_password_is_read(self):
        restricted = encrypt_pdf(build_pdf("Editing is restricted."), user_password="")

        self.assertEqual(PypdfReader().extract_text(restricted), "Editing is restricted.")

    def test_pdf_over_page_limit_is_refused(self):
        with self.assertRaisesMessage(DocumentExtractionError, "The PDF has 3 pages. The limit is 2 pages"):
            PypdfReader(max_pages=2).extract_text(build_pdf("One", "Two", "Three"))
