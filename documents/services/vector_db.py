import logging

import numpy as np
from django.db import transaction

from documents.models import Fragment
from documents.services.document_chunker import DocumentChunker
from proj3.services.fast_embed_embedder import FastEmbedEmbedder

logger = logging.getLogger(__name__)


class VectorDB:
    """Chunk, embed, and rank document fragments."""

    __TOP_K_DEFAULT = 5
    __MINIMUM_SIMILARITY = 0.2

    @classmethod
    def ingest_document(cls, document, embedder=None):
        """Replace this document's fragments with vectors for its text."""
        chunks = DocumentChunker().chunk(document.title, document.text)
        if not chunks:
            logger.error("Document %s has no text to ingest.", document.pk)
            raise ValueError("This document has no text to ingest.")
        vectors = cls.__embedder(embedder).embed(
            [chunk.text_to_embed for chunk in chunks]
        )
        cls.__replace_fragments(document, chunks, vectors)

    @classmethod
    def retrieve_fragments(cls, prompt, user, embedder=None):
        """Return the closest visible fragments for a prompt.

        `user` is accepted so owned documents can be included later.
        """
        fragments = cls.__visible_fragments(user)
        if not fragments:
            return []
        prompt_vector = cls.__embedder(embedder).embed([prompt])[0]
        scored = cls.__score_fragments(fragments, prompt_vector)
        return cls.__top_fragments(scored)

    @classmethod
    def compare_text(cls, text1, text2, embedder=None):
        """Return the cosine similarity between two texts."""
        vector1, vector2 = cls.__embedder(embedder).embed([text1, text2])
        return cls.__compare_vectors(vector1, vector2)

    @staticmethod
    def __compare_vectors(v1, v2):
        """Return cosine similarity in the range 0 to 1."""
        left = np.asarray(v1, dtype=np.float64)
        right = np.asarray(v2, dtype=np.float64)
        if left.shape != right.shape:
            raise ValueError("Vectors must be the same length.")
        left_norm = np.linalg.norm(left)
        right_norm = np.linalg.norm(right)
        if left_norm == 0 or right_norm == 0:
            return 0.0
        similarity = float(np.dot(left, right) / (left_norm * right_norm))
        return min(1.0, max(0.0, similarity))

    @staticmethod
    def __embedder(embedder):
        if embedder is None:
            return FastEmbedEmbedder.get_shared()
        return embedder

    @classmethod
    def __replace_fragments(cls, document, chunks, vectors):
        if len(vectors) != len(chunks):
            raise RuntimeError(
                "The embedder returned a different number of vectors than passages."
            )
        rows = [
            Fragment(
                document=document,
                content=chunk.content,
                vectorization=cls.__as_list(vector),
            )
            for chunk, vector in zip(chunks, vectors)
        ]
        with transaction.atomic():
            document.fragments.all().delete()
            Fragment.objects.bulk_create(rows)

    @staticmethod
    def __as_list(vector):
        return np.asarray(vector, dtype=np.float64).tolist()

    @classmethod
    def __visible_fragments(cls, user):
        return [
            fragment
            for fragment in Fragment.objects.select_related("document")
            if fragment.document.available_to(user)
        ]

    @staticmethod
    def __score_fragments(fragments, prompt_vector):
        matrix = np.asarray(
            [fragment.vectorization for fragment in fragments],
            dtype=np.float64,
        )
        scores = matrix @ np.asarray(prompt_vector, dtype=np.float64)
        return list(zip(fragments, scores))

    @classmethod
    def __top_fragments(cls, scored, top_k=None):
        ranked = sorted(scored, key=lambda pair: pair[1], reverse=True)
        chosen = [
            fragment
            for fragment, score in ranked
            if score >= cls.__MINIMUM_SIMILARITY
        ]
        return chosen[: top_k or cls.__TOP_K_DEFAULT]