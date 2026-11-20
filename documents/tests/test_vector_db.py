from unittest.mock import patch

import numpy as np
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from documents.models import Document, MemoryDocument, TextDocument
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


class WordLimitEmbedder(FakeEmbedder):
    """Read only texts of up to max_words words, like a model with a token limit."""

    def __init__(self, max_words):
        self.max_words = max_words

    def fits(self, text):
        return len(text.split()) <= self.max_words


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

    def test_ingest_keeps_every_fragment_within_the_embedders_limit(self):
        document = save_text_document("Offices", " ".join(f"w{index}" for index in range(100)))
        embedder = WordLimitEmbedder(max_words=26)

        VectorDB.ingest_document(document, embedder=embedder)

        contents = list(document.fragments.order_by("id").values_list("content", flat=True))
        self.assertGreater(len(contents), 1)
        self.assertTrue(all(embedder.fits(f"Offices\n\n{content}") for content in contents))
        self.assertEqual(" ".join(contents).split(), [f"w{index}" for index in range(100)])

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

    def test_memory_fragments_are_limited_to_the_owner(self):
        owner = get_user_model().objects.create_user(username="owner", password="password")
        other = get_user_model().objects.create_user(username="other", password="password")
        memory = MemoryDocument.objects.create(
            user=owner,
            title="Housing need",
            text="The user needs temporary housing.",
        )
        save_text_document("Shelter", "Temporary housing is open nearby.")
        embedder = FakeEmbedder()
        VectorDB.ingest_document(memory, embedder=embedder)
        VectorDB.ingest_document(TextDocument.objects.get(title="Shelter"), embedder=embedder)

        owner_titles = self.__titles("where can I stay tonight", owner, embedder)
        other_titles = self.__titles("where can I stay tonight", other, embedder)

        self.assertIn("Housing need", owner_titles)
        self.assertIn("Shelter", owner_titles)
        self.assertNotIn("Housing need", other_titles)
        self.assertIn("Shelter", other_titles)

    def __titles(self, prompt, user, embedder):
        fragments = VectorDB.retrieve_fragments(prompt, user, embedder=embedder)
        return [fragment.document.title for fragment in fragments]
