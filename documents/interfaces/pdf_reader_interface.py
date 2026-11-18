from abc import ABC, abstractmethod


class PdfReaderInterface(ABC):
    """Turn the bytes of a PDF file into plain text."""

    @abstractmethod
    def extract_text(self, data: bytes) -> str:
        """Return the PDF's text, with a blank line between pages.

        Raise DocumentExtractionError when the file cannot be read.
        """
