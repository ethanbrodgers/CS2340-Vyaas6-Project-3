from unittest.mock import patch

import numpy as np
from django.test import SimpleTestCase, TestCase

from documents.models import Document, TextDocument
from documents.services.vector_db import VectorDB
from documents.tests.support import save_text_document
from proj3.interfaces.embedder_interface import EmbedderInterface


class CosineTests(SimpleTestCase):
    def test_identical_vectors_score_one(self):
        self.assertAlmostEqual(VectorDB.compare_vectors([1, 0], [1, 0]), 1.0)

    def test_perpendicular_vectors_score_zero(self):
        self.assertAlmostEqual(VectorDB.compare_vectors([1, 0], [0, 1]), 0.0)

    def test_opposite_vectors_score_zero(self):
        self.assertAlmostEqual(VectorDB.compare_vectors([1, 0], [-1, 0]), 0.0)

    def test_zero_vector_scores_zero(self):
        self.assertEqual(VectorDB.compare_vectors([0, 0], [1, 0]), 0.0)


class FakeEmbedder(EmbedderInterface):
    """Map shelter language and everything else onto two fixed directions."""

    def embed(self, texts):
        rows = [self.__vector(text) for text in texts]
        return np.vstack(rows)

    def __vector(self, text):
        vector = np.zeros(384, dtype=np.float32)
        if self.__is_shelter_text(text):
            vector[0] = 1.0
        else:
            vector[1] = 1.0
        return vector

    def __is_shelter_text(self, text):
        lowered = text.lower()
        return any(word in lowered for word in ("stay", "housing", "shelter"))


class VectorDBTests(TestCase):
    def test_reingest_replaces_fragments(self):
        document = save_text_document("Shelter", "alpha alpha alpha")
        VectorDB.ingest_document(document, embedder=FakeEmbedder())

        document.text = "beta beta beta"
        document.save()
        VectorDB.ingest_document(document, embedder=FakeEmbedder())

        contents = list(document.fragments.values_list("content", flat=True))
        stored = document.fragments.get().vectorization
        self.assertEqual(contents, ["beta beta beta"])
        self.assertEqual(len(stored), 384)

    def test_paraphrase_direction_outranks_unrelated_text(self):
        save_text_document("Shelter", "Temporary housing is open nearby.")
        save_text_document("Weather", "Rain is expected through the weekend.")
        embedder = FakeEmbedder()
        shelter = TextDocument.objects.get(title="Shelter")
        weather = TextDocument.objects.get(title="Weather")
        for document in (shelter, weather):
            VectorDB.ingest_document(document, embedder=embedder)

        fragments = VectorDB.retrieve_fragments(
            "where can I stay tonight",
            user=None,
            embedder=embedder,
        )

        self.assertEqual(fragments[0].document.title, "Shelter")
        self.assertNotIn("Weather", [fragment.document.title for fragment in fragments])

    def test_retrieval_does_not_load_full_document_text(self):
        document = save_text_document("Shelter", "Temporary housing is open nearby.")
        VectorDB.ingest_document(document, embedder=FakeEmbedder())

        fragments = VectorDB.retrieve_fragments("housing", user=None, embedder=FakeEmbedder())

        self.assertIn("text", fragments[0].document.get_deferred_fields())

    def test_retrieval_finds_new_text_after_reingest(self):
        document = save_text_document("Notes", "Rain is expected.")
        VectorDB.ingest_document(document, embedder=FakeEmbedder())
        VectorDB.retrieve_fragments("housing", user=None, embedder=FakeEmbedder())

        document.text = "Temporary housing is open."
        document.save()
        VectorDB.ingest_document(document, embedder=FakeEmbedder())
        fragments = VectorDB.retrieve_fragments("housing", user=None, embedder=FakeEmbedder())

        self.assertEqual([fragment.content for fragment in fragments], ["Temporary housing is open."])

    def test_retrieval_skips_documents_the_user_cannot_see(self):
        for title in ("Hidden", "Shown"):
            document = save_text_document(title, "Temporary housing is open nearby.")
            VectorDB.ingest_document(document, embedder=FakeEmbedder())

        with patch.object(Document, "available_to", lambda doc, user: doc.title != "Hidden"):
            fragments = VectorDB.retrieve_fragments("housing", user=None, embedder=FakeEmbedder())

        self.assertEqual([fragment.document.title for fragment in fragments], ["Shown"])
