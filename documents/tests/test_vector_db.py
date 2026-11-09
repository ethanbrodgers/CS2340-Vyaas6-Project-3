import numpy as np
from django.test import SimpleTestCase, TestCase

from documents.models import TextDocument
from documents.services.vector_db import VectorDB
from documents.tests.support import save_text_document
from proj3.interfaces.embedder_interface import EmbedderInterface


class ScriptedEmbedder(EmbedderInterface):
    """Return a predetermined vector for each text."""

    def __init__(self, vectors_by_text):
        self.__vectors_by_text = vectors_by_text

    def embed(self, texts):
        rows = [
            np.asarray(self.__vectors_by_text[text], dtype=np.float64)
            for text in texts
        ]
        return np.vstack(rows)


class CosineTests(SimpleTestCase):
    def test_identical_vectors_score_one(self):
        score = self.__compare("left", [1, 0], "right", [1, 0])
        self.assertAlmostEqual(score, 1.0)

    def test_perpendicular_vectors_score_zero(self):
        score = self.__compare("left", [1, 0], "right", [0, 1])
        self.assertAlmostEqual(score, 0.0)

    def test_opposite_vectors_score_zero(self):
        score = self.__compare("left", [1, 0], "right", [-1, 0])
        self.assertAlmostEqual(score, 0.0)

    def test_zero_vector_scores_zero(self):
        score = self.__compare("left", [0, 0], "right", [1, 0])
        self.assertEqual(score, 0.0)

    def __compare(self, text1, vector1, text2, vector2):
        embedder = ScriptedEmbedder({text1: vector1, text2: vector2})
        return VectorDB.compare_text(text1, text2, embedder=embedder)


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
