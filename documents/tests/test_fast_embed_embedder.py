import numpy as np
from django.test import SimpleTestCase

from documents.services.vector_db import VectorDB
from proj3.services.fast_embed_embedder import FastEmbedEmbedder


class FastEmbedEmbedderTests(SimpleTestCase):
    def test_paraphrase_outranks_unrelated_sentence(self):
        embedder = FastEmbedEmbedder.get_shared()
        vectors = embedder.embed([
            "where can I stay tonight",
            "emergency shelters have beds for people who need a place to sleep",
            "the stock market closed higher today",
        ])
        norms = np.linalg.norm(vectors, axis=1)
        housing_score = VectorDB.__compare_vectors(vectors[0], vectors[1])
        weather_score = VectorDB.__compare_vectors(vectors[0], vectors[2])

        self.assertEqual(vectors.shape, (3, 384))
        np.testing.assert_allclose(norms, np.ones(3), atol=1e-5)
        self.assertGreater(housing_score, weather_score)
