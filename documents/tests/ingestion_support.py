# Test stand-ins for PDF files, web servers, and address lookups, so tests never use the network.
import io
import socket

import requests
from requests.structures import CaseInsensitiveDict

from documents.errors import DocumentExtractionError
from documents.interfaces.page_fetcher_interface import FetchedPage, PageFetcherInterface


def build_pdf(*page_texts):
    """Return the bytes of a small, valid PDF with one line of text on each page."""
    page_ids = [4 + 2 * index for index in range(len(page_texts))]
    objects = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [%s] /Count %d >>"
        % (b" ".join(b"%d 0 R" % page_id for page_id in page_ids), len(page_ids)),
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    for page_id, text in zip(page_ids, page_texts):
        objects[page_id] = _page_object(page_id + 1)
        objects[page_id + 1] = _content_stream(text)
    return _assemble(objects)


def _page_object(content_id):
    return (
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % content_id
    )


def _content_stream(text):
    stream = b"BT /F1 12 Tf 72 720 Td (%s) Tj ET" % text.encode("latin-1")
    return b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream)


def _assemble(objects):
    output = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for object_id in sorted(objects):
        offsets[object_id] = len(output)
        output += b"%d 0 obj\n%s\nendobj\n" % (object_id, objects[object_id])
    xref_start = len(output)
    size = max(objects) + 1
    output += b"xref\n0 %d\n0000000000 65535 f \n" % size
    for object_id in range(1, size):
        output += b"%010d 00000 n \n" % offsets[object_id]
    output += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref_start)
    return bytes(output)


def encrypt_pdf(data, user_password):
    """Return the PDF encrypted with RC4, which pypdf can handle without extra packages."""
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    writer.encrypt(user_password=user_password, owner_password="owner", algorithm="RC4-128")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def blank_pdf():
    """Return a valid one-page PDF with no text on it."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def make_response(status=200, body=b"", headers=None, url="https://example.org/"):
    """Return a real requests Response that reads its body from memory."""
    response = requests.Response()
    response.status_code = status
    response.reason = {200: "OK", 404: "Not Found", 500: "Internal Server Error"}.get(status, "")
    response.headers = CaseInsensitiveDict(headers or {})
    response.raw = io.BytesIO(body)
    response.url = url
    return response


def html_response(html, charset="utf-8", **kwargs):
    """Return a 200 response carrying an HTML page."""
    headers = {"Content-Type": f"text/html; charset={charset}"}
    return make_response(body=html.encode(charset), headers=headers, **kwargs)


class FakeSession:
    """Stands in for requests.Session: answers each address with a prepared response or error."""

    def __init__(self, responses):
        self.responses = responses
        self.requested = []
        self.last_kwargs = None

    def get(self, url, **kwargs):
        """Record the request and return or raise what was prepared for this address."""
        self.requested.append(url)
        self.last_kwargs = kwargs
        answer = self.responses[url]
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeResolver:
    """Stands in for socket.getaddrinfo, answering each host with fixed IP addresses."""

    def __init__(self, addresses=None, default="93.184.216.34"):
        self.addresses = addresses or {}
        self.default = default

    def __call__(self, host, port, proto=0):
        """Return getaddrinfo-shaped results, or raise gaierror for unknown hosts."""
        found = self.addresses.get(host, self.default)
        if found is None:
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        ips = found if isinstance(found, list) else [found]
        return [(socket.AF_INET, socket.SOCK_STREAM, proto, "", (ip, 0)) for ip in ips]


class StubPageFetcher(PageFetcherInterface):
    """Returns prepared HTML, or raises a prepared extraction error, without using the network."""

    def __init__(self, html="", error=None):
        self.html = html
        self.error = error
        self.fetched = []

    def fetch(self, url):
        """Return the prepared page for any address."""
        self.fetched.append(url)
        if self.error is not None:
            raise DocumentExtractionError(self.error)
        return FetchedPage(url=url, html=self.html)


ARTICLE_HTML = """<!doctype html>
<html><head><title>Disaster Housing Help</title><style>body { color: red; }</style></head>
<body>
<header><nav><a href="/">Home</a> <a href="/about">About</a></nav></header>
<main>
<h1>Temporary housing</h1>
<p>FEMA can pay for a hotel while your home is repaired.</p>
<p>Apply within 60 days of the disaster declaration.</p>
</main>
<footer>Copyright notice and site links</footer>
<script>trackVisitor();</script>
</body></html>"""
