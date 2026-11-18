# Keeps web page ingestion from reaching the server itself or private networks.
import ipaddress
import logging
import socket
from urllib.parse import urlsplit

from documents.errors import DocumentExtractionError

logger = logging.getLogger(__name__)


class UrlSafetyChecker:
    """Allow only http/https addresses on standard ports whose host is on the public internet."""

    ALLOWED_PORTS = {"http": 80, "https": 443}

    def __init__(self, resolve=socket.getaddrinfo):
        self.__resolve = resolve

    def check(self, url):
        """Raise DocumentExtractionError unless the address is safe to request."""
        parts = urlsplit(url)
        self.__check_scheme_and_port(parts)
        if parts.username or parts.password:
            raise DocumentExtractionError("Addresses with a user name or password are not allowed")
        if not parts.hostname:
            raise DocumentExtractionError("The address has no site name")
        for address in self.__addresses(parts.hostname):
            self.__check_public(parts.hostname, address)

    def __check_scheme_and_port(self, parts):
        scheme = parts.scheme.lower()
        if scheme not in self.ALLOWED_PORTS:
            raise DocumentExtractionError("Only http:// and https:// addresses can be added")
        try:
            port = parts.port
        except ValueError as error:
            raise DocumentExtractionError("The address has an invalid port number") from error
        if port is not None and port != self.ALLOWED_PORTS[scheme]:
            raise DocumentExtractionError(
                "Only standard web addresses can be added (no custom port numbers)"
            )

    def __addresses(self, host):
        try:
            results = self.__resolve(host, None, proto=socket.IPPROTO_TCP)
        except (socket.gaierror, UnicodeError) as error:
            raise DocumentExtractionError(
                f"The site '{host}' could not be found. Check the address"
            ) from error
        addresses = {result[4][0] for result in results}
        if not addresses:
            raise DocumentExtractionError(f"The site '{host}' could not be found. Check the address")
        return addresses

    @staticmethod
    def __check_public(host, address):
        ip = ipaddress.ip_address(address.split("%", 1)[0])
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            logger.warning("Refused web page address for %s, which resolves to %s.", host, ip)
            raise DocumentExtractionError(
                "This address points to a private or local network, which cannot be added"
            )
