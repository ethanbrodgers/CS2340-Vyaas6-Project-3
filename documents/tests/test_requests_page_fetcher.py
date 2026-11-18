import requests
from django.test import SimpleTestCase

from documents.errors import DocumentExtractionError
from documents.services.requests_page_fetcher import RequestsPageFetcher
from documents.services.url_safety_checker import UrlSafetyChecker
from documents.tests.ingestion_support import FakeResolver, FakeSession, html_response, make_response

PAGE = "https://example.org/page"


class RequestsPageFetcherTests(SimpleTestCase):
    def test_returns_html_of_public_page(self):
        session = FakeSession({PAGE: html_response("<p>Hello</p>")})

        page = self.__fetcher(session).fetch(PAGE)

        self.assertEqual(page.url, PAGE)
        self.assertEqual(page.html, "<p>Hello</p>")

    def test_requests_use_timeouts_streaming_and_no_automatic_redirects(self):
        session = FakeSession({PAGE: html_response("<p>Hello</p>")})

        self.__fetcher(session).fetch(PAGE)

        self.assertEqual(session.last_kwargs["timeout"], RequestsPageFetcher.TIMEOUT)
        self.assertTrue(session.last_kwargs["stream"])
        self.assertFalse(session.last_kwargs["allow_redirects"])

    def test_follows_redirect_to_public_page(self):
        session = FakeSession({
            PAGE: self.__redirect("/moved"),
            "https://example.org/moved": html_response("<p>Moved</p>"),
        })

        page = self.__fetcher(session).fetch(PAGE)

        self.assertEqual(page.url, "https://example.org/moved")
        self.assertEqual(page.html, "<p>Moved</p>")

    def test_redirect_to_internal_address_is_refused_before_requesting_it(self):
        session = FakeSession({PAGE: self.__redirect("http://internal.test/admin")})
        resolver = FakeResolver({"internal.test": "127.0.0.1"})

        with self.assertLogs("documents.services.url_safety_checker", "WARNING"):
            with self.assertRaisesMessage(DocumentExtractionError, "private or local network"):
                self.__fetcher(session, resolver).fetch(PAGE)

        self.assertEqual(session.requested, [PAGE])

    def test_too_many_redirects_are_refused(self):
        session = FakeSession({PAGE: self.__redirect(PAGE)})

        with self.assertRaisesMessage(DocumentExtractionError, "redirected more than 5 times"):
            self.__fetcher(session).fetch(PAGE)

    def test_http_error_is_reported_with_status(self):
        session = FakeSession({PAGE: make_response(404, headers={"Content-Type": "text/html"})})

        with self.assertRaisesMessage(DocumentExtractionError, "HTTP 404 Not Found"):
            self.__fetcher(session).fetch(PAGE)

    def test_sign_in_required_page_is_reported(self):
        session = FakeSession({PAGE: make_response(403, headers={"Content-Type": "text/html"})})

        with self.assertRaisesMessage(DocumentExtractionError, "refused access (HTTP 403)"):
            self.__fetcher(session).fetch(PAGE)

    def test_timeout_is_reported(self):
        session = FakeSession({PAGE: requests.Timeout("read timed out")})

        with self.assertRaisesMessage(DocumentExtractionError, "took too long to respond"):
            self.__fetcher(session).fetch(PAGE)

    def test_unreachable_site_is_reported(self):
        session = FakeSession({PAGE: requests.ConnectionError("refused")})

        with self.assertLogs("documents.services.requests_page_fetcher", "WARNING"):
            with self.assertRaisesMessage(DocumentExtractionError, "Could not connect to the site"):
                self.__fetcher(session).fetch(PAGE)

    def test_pdf_address_points_to_pdf_upload(self):
        session = FakeSession({PAGE: make_response(headers={"Content-Type": "application/pdf"})})

        with self.assertRaisesMessage(DocumentExtractionError, "use PDF upload instead"):
            self.__fetcher(session).fetch(PAGE)

    def test_non_html_response_is_refused(self):
        session = FakeSession({PAGE: make_response(headers={"Content-Type": "image/png"})})

        with self.assertRaisesMessage(DocumentExtractionError, "not a web page (it returned 'image/png')"):
            self.__fetcher(session).fetch(PAGE)

    def test_declared_size_over_limit_is_refused(self):
        headers = {"Content-Type": "text/html", "Content-Length": str(RequestsPageFetcher.MAX_BYTES + 1)}
        session = FakeSession({PAGE: make_response(headers=headers)})

        with self.assertRaisesMessage(DocumentExtractionError, "larger than the 5 MB limit"):
            self.__fetcher(session).fetch(PAGE)

    def test_body_over_limit_is_refused_while_reading(self):
        body = b"a" * (RequestsPageFetcher.MAX_BYTES + 1)
        session = FakeSession({PAGE: make_response(body=body, headers={"Content-Type": "text/html"})})

        with self.assertRaisesMessage(DocumentExtractionError, "larger than the 5 MB limit"):
            self.__fetcher(session).fetch(PAGE)

    def test_page_encoding_from_header_and_meta_tag(self):
        word = "Caf\u00e9"
        latin_page = html_response(f"<p>{word}</p>", charset="latin-1")
        meta_body = f'<meta charset="windows-1252"><p>{word}</p>'.encode("cp1252")
        meta_page = make_response(body=meta_body, headers={"Content-Type": "text/html"})
        session = FakeSession({PAGE: latin_page, "https://example.org/meta": meta_page})

        self.assertIn(word, self.__fetcher(session).fetch(PAGE).html)
        self.assertIn(word, self.__fetcher(session).fetch("https://example.org/meta").html)

    @staticmethod
    def __fetcher(session, resolver=None):
        checker = UrlSafetyChecker(resolve=resolver or FakeResolver())
        return RequestsPageFetcher(safety_checker=checker, session=session)

    @staticmethod
    def __redirect(location):
        return make_response(302, headers={"Location": location})
