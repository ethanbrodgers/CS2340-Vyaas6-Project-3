from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class FetchedPage:
    """The HTML of a downloaded web page and the address it was finally read from."""

    url: str
    html: str


class PageFetcherInterface(ABC):
    """Download one public web page."""

    @abstractmethod
    def fetch(self, url: str) -> FetchedPage:
        """Return the page's HTML.

        Raise DocumentExtractionError when the page cannot be downloaded.
        """
