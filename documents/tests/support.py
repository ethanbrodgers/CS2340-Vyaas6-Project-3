import numpy as np

from documents.models import TextDocument
from proj3.interfaces.embedder_interface import EmbedderInterface


def save_text_document(title, text, **fields):
    """Save a text document with the given raw text."""
    return TextDocument.objects.create(title=title, text=text, **fields)


class ConstantEmbedder(EmbedderInterface):
    """Embedder for tests that returns the same small vector for every text."""

    def embed(self, texts):
        """Return one identical normalized vector per text."""
        return np.tile(np.array([1.0, 0.0], dtype=np.float32), (len(texts), 1))


class FailingEmbedder(EmbedderInterface):
    """Embedder for tests that fails the way an unavailable model would."""

    MESSAGE = "Could not load the embedding model."

    def embed(self, texts):
        """Raise the same error type the real embedder raises on failure."""
        raise RuntimeError(self.MESSAGE)
