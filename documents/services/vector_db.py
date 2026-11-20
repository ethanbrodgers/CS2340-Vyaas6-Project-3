import logging

import numpy as np
from django.db import transaction

from documents.models import Fragment
from documents.services.document_chunker import DocumentChunker
from documents.services.fragment_index import FragmentIndex
from proj3.services.fast_embed_embedder import FastEmbedEmbedder

logger = logging.getLogger(__name__)


class VectorDB:
    """Chunk, embed, and rank document fragments."""

    __TOP_K_DEFAULT = 5
    __MINIMUM_SIMILARITY = 0.2
    # How many ranked fragments to load from the database at a time while filtering.
    __LOAD_BATCH = 20

    @classmethod
    def ingest_document(cls, document, embedder=None):
        """Replace this document's fragments with vectors for its text."""
        embedder = cls.__embedder(embedder)
        chunks = DocumentChunker(embedder.fits).chunk(document.title, document.text)
        if not chunks:
            logger.error("Document %s has no text to ingest.", document.pk)
            raise ValueError("This document has no text to ingest.")
        vectors = embedder.embed([chunk.text_to_embed for chunk in chunks])
        cls.__replace_fragments(document, chunks, vectors)

    @classmethod
    def retrieve_fragments(cls, prompt, user, embedder=None, index=None):
        """Return the closest visible fragments for a prompt.

        `user` is accepted so owned documents can be included later.
        """
        index = index or FragmentIndex.get_shared()
        if index.is_empty():
            return []
        prompt_vector = cls.__embedder(embedder).embed([prompt])[0]
        ranked_ids = index.rank(prompt_vector, cls.__MINIMUM_SIMILARITY)
        return cls.__first_visible(ranked_ids, user, cls.__TOP_K_DEFAULT)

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
        FragmentIndex.get_shared().invalidate()

    @staticmethod
    def __as_list(vector):
        return np.asarray(vector, dtype=np.float64).tolist()

    @classmethod
    def __first_visible(cls, ranked_ids, user, top_k):
        chosen = []
        for start in range(0, len(ranked_ids), cls.__LOAD_BATCH):
            batch = ranked_ids[start:start + cls.__LOAD_BATCH]
            chosen.extend(cls.__visible_in(batch, user))
            if len(chosen) >= top_k:
                break
        return chosen[:top_k]

    @staticmethod
    def __visible_in(fragment_ids, user):
        # Without the defer, every fragment row would carry a copy of its document's full text.
        fragments = Fragment.objects.select_related("document").defer("document__text")
        by_id = fragments.in_bulk(fragment_ids)
        # Skips IDs deleted since the index was built, and keeps the ranked order.
        return [
            by_id[fragment_id]
            for fragment_id in fragment_ids
            if fragment_id in by_id and by_id[fragment_id].document.available_to(user)
        ]