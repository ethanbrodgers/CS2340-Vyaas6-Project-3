import numpy as np
from django.test import SimpleTestCase

from documents.services.vector_db import VectorDB
from proj3.services.fast_embed_embedder import FastEmbedEmbedder


class FastEmbedEmbedderTests(SimpleTestCase):
    def test_paraphrase_outranks_unrelated_sentence(self):
        embedder = FastEmbedEmbedder.get_shared()
        prompt = "where can I stay tonight"
        shelter = "emergency shelters have beds for people who need a place to sleep"
        market = "the stock market closed higher today"
        vectors = embedder.embed([prompt, shelter, market])
        norms = np.linalg.norm(vectors, axis=1)
        housing_score = VectorDB.compare_text(prompt, shelter, embedder=embedder)
        market_score = VectorDB.compare_text(prompt, market, embedder=embedder)

        self.assertEqual(vectors.shape, (3, 384))
        np.testing.assert_allclose(norms, np.ones(3), atol=1e-5)
        self.assertGreater(housing_score, market_score)
