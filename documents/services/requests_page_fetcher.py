# Downloads one public web page with the requests package, within time and size limits.
import codecs
import logging
import re
import time
from urllib.parse import urljoin

import requests

from documents.errors import DocumentExtractionError
from documents.interfaces.page_fetcher_interface import FetchedPage, PageFetcherInterface
from documents.services.url_safety_checker import UrlSafetyChecker

logger = logging.getLogger(__name__)


class RequestsPageFetcher(PageFetcherInterface):
    """Download an HTML page, checking every address (including redirects) before requesting it."""

    MAX_BYTES = 5 * 1024 * 1024
    MAX_REDIRECTS = 5
    # Seconds to connect, and to wait for each piece of the response.
    TIMEOUT = (5, 15)
    # Seconds allowed for the whole download, so a slow trickle of data cannot run forever.
    TOTAL_SECONDS = 30
    HTML_TYPES = ("text/html", "application/xhtml+xml")
    __CHUNK_BYTES = 64 * 1024
    __HEADERS = {
        "User-Agent": "Project3-DocumentIngestion/1.0",
        "Accept": "text/html,application/xhtml+xml;q=0.9",
    }
    __META_CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([\w-]+)""", re.IGNORECASE)

    def __init__(self, safety_checker=None, session=None):
        self.__checker = safety_checker or UrlSafetyChecker()
        self.__session = session or requests.Session()

    def fetch(self, url):
        """Return the page's HTML, or raise DocumentExtractionError with the reason."""
        for _ in range(self.MAX_REDIRECTS + 1):
            self.__checker.check(url)
            response = self.__request(url)
            with response:
                if not response.is_redirect:
                    return FetchedPage(url=url, html=self.__read_page(response))
                url = urljoin(url, response.headers["Location"])
        raise DocumentExtractionError(
            f"The page redirected more than {self.MAX_REDIRECTS} times"
        )

    def __request(self, url):
        try:
            return self.__session.get(
                url,
                headers=self.__HEADERS,
                timeout=self.TIMEOUT,
                stream=True,
                allow_redirects=False,
            )
        except requests.Timeout as error:
            raise DocumentExtractionError("The site took too long to respond") from error
        except requests.ConnectionError as error:
            logger.warning("Could not connect to %s: %s", url, error)
            raise DocumentExtractionError("Could not connect to the site") from error
        except requests.RequestException as error:
            logger.warning("Could not download %s: %s", url, error)
            raise DocumentExtractionError("The page could not be downloaded") from error

    def __read_page(self, response):
        self.__check_status(response)
        self.__check_content_type(response)
        self.__check_declared_size(response)
        body = self.__read_body(response)
        return body.decode(self.__encoding(response, body), errors="replace")

    @staticmethod
    def __check_status(response):
        if response.status_code in (401, 403):
            raise DocumentExtractionError(
                f"The site refused access (HTTP {response.status_code}). It may require signing in "
                "or block automated downloads. Save the page as a PDF and upload that instead"
            )
        if response.status_code >= 400:
            raise DocumentExtractionError(
                f"The site returned an error (HTTP {response.status_code} {response.reason})"
            )

    def __check_content_type(self, response):
        content_type = self.__media_type(response)
        if content_type == "application/pdf":
            raise DocumentExtractionError(
                "This address is a PDF file. Download it and use PDF upload instead"
            )
        if content_type not in self.HTML_TYPES:
            raise DocumentExtractionError(
                f"This address is not a web page (it returned '{content_type or 'unknown'}')"
            )

    @staticmethod
    def __media_type(response):
        return response.headers.get("Content-Type", "").split(";")[0].strip().lower()

    def __check_declared_size(self, response):
        declared = response.headers.get("Content-Length", "")
        if declared.isdigit() and int(declared) > self.MAX_BYTES:
            raise self.__too_large()

    def __read_body(self, response):
        deadline = time.monotonic() + self.TOTAL_SECONDS
        body = bytearray()
        try:
            for chunk in response.iter_content(self.__CHUNK_BYTES):
                body.extend(chunk)
                if len(body) > self.MAX_BYTES:
                    raise self.__too_large()
                if time.monotonic() > deadline:
                    raise DocumentExtractionError("The site took too long to send the page")
        except requests.RequestException as error:
            raise DocumentExtractionError("The page could not be fully downloaded") from error
        return bytes(body)

    def __too_large(self):
        limit_mb = self.MAX_BYTES // (1024 * 1024)
        return DocumentExtractionError(f"The page is larger than the {limit_mb} MB limit")

    def __encoding(self, response, body):
        declared = self.__header_charset(response) or self.__meta_charset(body)
        if declared is None:
            return "utf-8"
        try:
            return codecs.lookup(declared).name
        except LookupError:
            logger.warning("Unknown page encoding '%s'; reading it as UTF-8.", declared)
            return "utf-8"

    @staticmethod
    def __header_charset(response):
        match = re.search(r"charset=[\"']?([\w-]+)", response.headers.get("Content-Type", ""), re.I)
        return match.group(1) if match else None

    def __meta_charset(self, body):
        match = self.__META_CHARSET.search(body[:4096])
        return match.group(1).decode("ascii") if match else None
