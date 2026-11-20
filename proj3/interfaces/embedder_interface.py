from abc import ABC, abstractmethod

import numpy as np


class EmbedderInterface(ABC):
    """Turn a list of strings into one vector per string."""

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray:
        """Return one normalized vector per text."""

    def fits(self, text: str) -> bool:
        """Return whether all of the text is read when embedded; providers with a length limit override this."""
        return True
