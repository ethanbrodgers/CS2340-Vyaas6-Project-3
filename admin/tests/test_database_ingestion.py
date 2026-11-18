from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accounts.models import UserProfile
from admin.tests.test_database_page import RoleLoginTestCase
from documents.models import Document, PdfDocument, WebDocument
from documents.tests.ingestion_support import ARTICLE_HTML, StubPageFetcher, blank_pdf, build_pdf
from documents.tests.support import ConstantEmbedder
from proj3.services.fast_embed_embedder import FastEmbedEmbedder

URL = "https://www.fema.gov/assistance/housing"


class AddDocumentDialogTests(RoleLoginTestCase):
    def test_dialog_offers_text_pdf_and_web_page(self):
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(reverse("admin_tools:database"))

        for value in ("text", "pdf", "web"):
            self.assertContains(response, f'value="{value}"')
            self.assertContains(response, f'id="document-source-{value}"')
        self.assertContains(response, reverse("admin_tools:document_upload_pdf"))
        self.assertContains(response, reverse("admin_tools:document_add_weblink"))
        self.assertContains(response, 'accept=".pdf,application/pdf"')
        self.assertContains(response, 'type="url"')

    def test_text_form_is_shown_first(self):
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(reverse("admin_tools:database"))

        self.assertContains(response, 'data-source-panel="text" >')
        self.assertContains(response, 'data-source-panel="pdf" hidden')
        self.assertContains(response, 'data-source-panel="web" hidden')


class PdfUploadPageTests(RoleLoginTestCase):
    def setUp(self):
        self.log_in_as(UserProfile.DEVELOPER)

    def test_valid_pdf_is_added_with_success_message(self):
        response = self.__upload(self.__pdf("shelter-guide.pdf", build_pdf("Find a shelter.")), follow=True)

        self.assertRedirects(response, reverse("admin_tools:database"))
        self.assertContains(response, "&#x27;shelter-guide&#x27; was added and split into 1 passage.")
        self.assertContains(response, "<td>PDF</td>", html=True)
        self.assertEqual(PdfDocument.objects.get().original_filename, "shelter-guide.pdf")

    def test_missing_file_is_rejected_and_pdf_form_reopens(self):
        response = self.__upload(None)

        self.__assert_rejected(response, "Choose a PDF file to upload.")
        self.assertContains(response, "data-open-on-load", status_code=400)
        self.assertContains(response, 'data-source-panel="pdf" >', status_code=400)
        self.assertContains(response, 'data-source-panel="text" hidden', status_code=400)

    def test_wrong_file_type_is_rejected(self):
        response = self.__upload(self.__pdf("notes.txt", b"%PDF-1.4"))

        self.__assert_rejected(response, "&#x27;notes.txt&#x27; is not supported. Upload a .pdf file.")

    def test_file_that_is_not_really_a_pdf_is_rejected(self):
        response = self.__upload(self.__pdf("fake.pdf", b"Just some text."))

        self.__assert_rejected(response, "&#x27;fake.pdf&#x27; is not a valid PDF file.")

    def test_empty_file_is_rejected(self):
        response = self.__upload(self.__pdf("empty.pdf", b""))

        self.__assert_rejected(response, "The PDF file is empty.")

    def test_file_over_size_limit_is_rejected(self):
        big = b"%PDF-1.4\n" + b"0" * (10 * 1024 * 1024)

        response = self.__upload(self.__pdf("big.pdf", big))

        self.__assert_rejected(response, "&#x27;big.pdf&#x27; is 10.0 MB. The limit is 10 MB.")

    def test_unreadable_pdf_shows_error_after_redirect(self):
        response = self.__upload(self.__pdf("scan.pdf", blank_pdf()), follow=True)

        self.assertContains(response, "&#x27;scan.pdf&#x27; could not be read: No text could be found")
        self.assertFalse(Document.objects.exists())

    def test_duplicate_pdf_shows_error(self):
        data = build_pdf("Find a shelter.")
        self.__upload(self.__pdf("guide.pdf", data))

        response = self.__upload(self.__pdf("guide-copy.pdf", data), follow=True)

        self.assertContains(response, "This PDF was already added as &#x27;guide&#x27;.")
        self.assertEqual(PdfDocument.objects.count(), 1)

    def test_end_user_cannot_upload_pdf(self):
        self.log_in_as(UserProfile.USER)

        response = self.__upload(self.__pdf("guide.pdf", build_pdf("Text.")))

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Document.objects.exists())

    def test_upload_requires_post(self):
        response = self.client.get(reverse("admin_tools:document_upload_pdf"))

        self.assertEqual(response.status_code, 405)

    def __assert_rejected(self, response, message):
        self.assertContains(response, message, status_code=400)
        self.assertContains(response, "The PDF was not added.", status_code=400)
        self.assertFalse(Document.objects.exists())

    def __upload(self, upload, title="", follow=False):
        data = {"pdf-title": title}
        if upload is not None:
            data["pdf-file"] = upload
        with patch.object(FastEmbedEmbedder, "get_shared", return_value=ConstantEmbedder()):
            return self.client.post(reverse("admin_tools:document_upload_pdf"), data, follow=follow)

    @staticmethod
    def __pdf(name, content):
        return SimpleUploadedFile(name, content, content_type="application/pdf")


class WebLinkPageTests(RoleLoginTestCase):
    def setUp(self):
        self.log_in_as(UserProfile.DEVELOPER)

    def test_valid_address_is_added_with_success_message(self):
        response = self.__submit(URL, fetcher=StubPageFetcher(ARTICLE_HTML), follow=True)

        self.assertRedirects(response, reverse("admin_tools:database"))
        self.assertContains(response, "&#x27;Disaster Housing Help&#x27; was added and split into")
        self.assertContains(response, "<td>Web page</td>", html=True)
        self.assertEqual(WebDocument.objects.get().source_url, URL)

    def test_missing_address_is_rejected_and_web_form_reopens(self):
        response = self.__submit("")

        self.__assert_rejected(response, "Enter a web address.")
        self.assertContains(response, 'data-source-panel="web" >', status_code=400)

    def test_malformed_address_is_rejected(self):
        response = self.__submit("http://")

        self.__assert_rejected(response, "Enter a full web address")

    def test_other_schemes_are_rejected(self):
        response = self.__submit("ftp://example.org/file.txt")

        self.__assert_rejected(response, "Only http:// and https:// addresses can be added.")

    def test_address_with_password_is_rejected(self):
        response = self.__submit("https://user:secret@example.org/")

        self.__assert_rejected(response, "Remove the user name and password from the address.")

    def test_out_of_range_port_is_rejected(self):
        response = self.__submit("https://example.org:99999/")

        self.__assert_rejected(response, "The address has an invalid port number.")

    def test_rejected_address_is_kept_in_the_form(self):
        response = self.__submit("ftp://example.org/file.txt")

        self.assertContains(response, 'value="ftp://example.org/file.txt"', status_code=400)

    def test_internal_address_is_refused_without_a_request(self):
        response = self.__submit("http://127.0.0.1/admin", fetcher=None, follow=True)

        self.assertContains(response, "private or local network")
        self.assertFalse(Document.objects.exists())

    def test_download_failure_shows_error(self):
        fetcher = StubPageFetcher(error="The site returned an error (HTTP 404 Not Found)")

        response = self.__submit(URL, fetcher=fetcher, follow=True)

        self.assertContains(response, "HTTP 404 Not Found). Nothing was saved.")
        self.assertFalse(Document.objects.exists())

    def test_duplicate_address_shows_error(self):
        self.__submit(URL, fetcher=StubPageFetcher(ARTICLE_HTML))

        response = self.__submit(URL + "#apply", fetcher=StubPageFetcher(ARTICLE_HTML), follow=True)

        self.assertContains(response, "This web page was already added as &#x27;Disaster Housing Help&#x27;.")
        self.assertEqual(WebDocument.objects.count(), 1)

    def test_end_user_cannot_add_web_page(self):
        self.log_in_as(UserProfile.USER)

        response = self.__submit(URL, fetcher=StubPageFetcher(ARTICLE_HTML))

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Document.objects.exists())

    def __assert_rejected(self, response, message):
        self.assertContains(response, message, status_code=400)
        self.assertContains(response, "The web page was not added.", status_code=400)
        self.assertFalse(Document.objects.exists())

    def __submit(self, url, title="", fetcher=None, follow=False):
        data = {"web-url": url, "web-title": title}
        with patch.object(FastEmbedEmbedder, "get_shared", return_value=ConstantEmbedder()):
            if fetcher is None:
                return self.__post(data, follow)
            with patch("documents.services.web_ingestion_service.RequestsPageFetcher", return_value=fetcher):
                return self.__post(data, follow)

    def __post(self, data, follow):
        return self.client.post(reverse("admin_tools:document_add_weblink"), data, follow=follow)
