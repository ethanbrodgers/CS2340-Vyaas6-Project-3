# Reads text out of PDF files with the pypdf package.
import io
import logging

from pypdf import PdfReader

from documents.errors import DocumentExtractionError
from documents.interfaces.pdf_reader_interface import PdfReaderInterface

logger = logging.getLogger(__name__)


class PypdfReader(PdfReaderInterface):
    """Extract the text layer of a PDF, page by page."""

    MAX_PAGES = 500
    __PAGE_BREAK = "\n\n"

    def __init__(self, max_pages=MAX_PAGES):
        self.__max_pages = max_pages

    def extract_text(self, data):
        """Return the PDF's text, with a blank line between pages."""
        reader = self.__open(data)
        self.__check_page_count(reader)
        pages = self.__page_texts(reader)
        return self.__PAGE_BREAK.join(page for page in pages if page.strip())

    def __open(self, data):
        try:
            reader = PdfReader(io.BytesIO(data))
        except Exception as error:
            # pypdf raises many different error types for damaged files.
            logger.warning("Could not open PDF: %s", error)
            raise DocumentExtractionError("The file is damaged or is not a valid PDF") from error
        if reader.is_encrypted:
            self.__unlock(reader)
        return reader

    @staticmethod
    def __unlock(reader):
        # Many PDFs are encrypted only to restrict editing and open without a password.
        try:
            unlocked = reader.decrypt("")
        except Exception as error:
            logger.warning("Could not decrypt PDF: %s", error)
            unlocked = False
        if not unlocked:
            raise DocumentExtractionError(
                "The PDF is password-protected or encrypted. Remove the protection and upload it again"
            )

    def __check_page_count(self, reader):
        try:
            page_count = len(reader.pages)
        except Exception as error:
            logger.warning("Could not count PDF pages: %s", error)
            raise DocumentExtractionError("The file is damaged or is not a valid PDF") from error
        if page_count > self.__max_pages:
            raise DocumentExtractionError(
                f"The PDF has {page_count:,} pages. The limit is {self.__max_pages:,} pages"
            )

    @staticmethod
    def __page_texts(reader):
        try:
            texts = [page.extract_text() or "" for page in reader.pages]
        except Exception as error:
            logger.warning("Could not extract PDF text: %s", error)
            raise DocumentExtractionError("The text in this PDF could not be read") from error
        # Null characters cannot be stored in some databases and carry no meaning.
        return [text.replace("\x00", "") for text in texts]
