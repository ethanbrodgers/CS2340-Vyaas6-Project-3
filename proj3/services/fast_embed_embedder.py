import logging
import threading

import numpy as np
from django.conf import settings

from proj3.interfaces.embedder_interface import EmbedderInterface

logger = logging.getLogger(__name__)


class FastEmbedEmbedder(EmbedderInterface):
    """Embed text with fastembed's MiniLM ONNX model."""

    __MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
    __DIMENSIONS = 384
    # The model reads at most this many tokens, counting its two marker tokens; the rest is ignored.
    __MAX_TOKENS = 256
    __shared = None
    __shared_lock = threading.Lock()

    def __init__(self, model):
        self.__model = model

    @classmethod
    def get_shared(cls):
        """Return the process-wide embedder, loading the model once even across threads."""
        if cls.__shared is not None:
            return cls.__shared
        with cls.__shared_lock:
            if cls.__shared is None:
                cls.__shared = cls(cls.__load_model())
        return cls.__shared

    @classmethod
    def __load_model(cls):
        from fastembed import TextEmbedding

        cache_dir = settings.BASE_DIR / "fastembed_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        try:
            return TextEmbedding(
                model_name=cls.__MODEL_NAME,
                cache_dir=str(cache_dir),
            )
        except Exception as error:
            logger.error("Could not load embedding model %s.", cls.__MODEL_NAME)
            raise RuntimeError(
                f"Could not load the embedding model ({cls.__MODEL_NAME}). {error}"
            ) from error

    def embed(self, texts):
        """Return one normalized vector per text."""
        if not texts:
            return np.zeros((0, self.__DIMENSIONS), dtype=np.float32)
        vectors = self.__stacked_vectors(texts)
        self.__check_dimensions(vectors)
        return self.__normalize(vectors)

    def fits(self, text):
        """Return whether the model reads all of the text instead of cutting it off."""
        # token_count stops counting at the model's limit, so reaching the limit means the text was cut.
        return self.__model.token_count(text) < self.__MAX_TOKENS

    def __stacked_vectors(self, texts):
        rows = [
            np.asarray(vector, dtype=np.float32)
            for vector in self.__model.embed(texts)
        ]
        return np.vstack(rows)

    def __check_dimensions(self, vectors):
        if vectors.shape[1] != self.__DIMENSIONS:
            raise RuntimeError(
                "The embedding model returned "
                f"{vectors.shape[1]} dimensions instead of {self.__DIMENSIONS}."
            )

    def __normalize(self, vectors):
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return vectors / norms
