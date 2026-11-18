from django.test import SimpleTestCase

from documents.errors import DocumentExtractionError
from documents.services.url_safety_checker import UrlSafetyChecker
from documents.tests.ingestion_support import FakeResolver

PRIVATE_NETWORK_MESSAGE = "private or local network"


class UrlSafetyCheckerTests(SimpleTestCase):
    def test_public_http_and_https_addresses_are_allowed(self):
        checker = UrlSafetyChecker(resolve=FakeResolver())

        checker.check("https://www.fema.gov/assistance")
        checker.check("http://www.fema.gov:80/assistance")

    def test_internal_addresses_are_refused(self):
        internal = {
            "loopback.test": "127.0.0.1",
            "private-10.test": "10.1.2.3",
            "private-192.test": "192.168.1.1",
            "private-172.test": "172.16.0.5",
            "metadata.test": "169.254.169.254",
            "unspecified.test": "0.0.0.0",
            "ipv6-loopback.test": "::1",
            "ipv6-private.test": "fd00::1",
            "mapped.test": "::ffff:127.0.0.1",
            "multicast.test": "224.0.0.1",
        }
        checker = UrlSafetyChecker(resolve=FakeResolver(internal))
        for host in internal:
            with self.subTest(host=host):
                with self.assertLogs("documents.services.url_safety_checker", "WARNING"):
                    with self.assertRaisesMessage(DocumentExtractionError, PRIVATE_NETWORK_MESSAGE):
                        checker.check(f"https://{host}/")

    def test_host_with_any_internal_address_is_refused(self):
        resolver = FakeResolver({"mixed.test": ["93.184.216.34", "10.0.0.1"]})

        with self.assertLogs("documents.services.url_safety_checker", "WARNING"):
            with self.assertRaisesMessage(DocumentExtractionError, PRIVATE_NETWORK_MESSAGE):
                UrlSafetyChecker(resolve=resolver).check("https://mixed.test/")

    def test_other_schemes_are_refused(self):
        for url in ("ftp://example.org/file", "file:///etc/passwd", "gopher://example.org/"):
            with self.subTest(url=url):
                with self.assertRaisesMessage(DocumentExtractionError, "Only http:// and https://"):
                    UrlSafetyChecker(resolve=FakeResolver()).check(url)

    def test_custom_ports_are_refused(self):
        for url in ("https://example.org:8443/", "http://example.org:22/", "http://example.org:443/"):
            with self.subTest(url=url):
                with self.assertRaisesMessage(DocumentExtractionError, "no custom port numbers"):
                    UrlSafetyChecker(resolve=FakeResolver()).check(url)

    def test_credentials_in_address_are_refused(self):
        with self.assertRaisesMessage(DocumentExtractionError, "user name or password"):
            UrlSafetyChecker(resolve=FakeResolver()).check("https://user:pass@example.org/")

    def test_unknown_site_is_reported(self):
        resolver = FakeResolver({"missing.test": None})

        with self.assertRaisesMessage(DocumentExtractionError, "could not be found"):
            UrlSafetyChecker(resolve=resolver).check("https://missing.test/")
