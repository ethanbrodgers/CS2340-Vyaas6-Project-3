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

    def test_fits_only_text_the_model_reads_whole(self):
        embedder = FastEmbedEmbedder.get_shared()
        office = "Greensboro Field Office 1500 Pinecroft Road Suite 401 Greensboro, NC 27407 (336) 547-4000 "

        self.assertTrue(embedder.fits("Where can I stay tonight?"))
        # About 180 words of addresses and phone numbers, which is well past the model's token limit.
        self.assertFalse(embedder.fits(office * 15))
