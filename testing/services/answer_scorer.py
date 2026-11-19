# Scores a chatbot answer by how close its meaning is to a test's ideal answer.
from django.conf import settings

from chatbot.services.citation_extractor import CitationExtractor
from documents.services.vector_db import VectorDB


class AnswerScorer:
    """Compare answers with embedding similarity and decide pass or fail."""

    def __init__(self, embedder=None, threshold=None):
        self.__embedder = embedder
        self.__threshold = settings.TESTING_PASS_THRESHOLD if threshold is None else threshold

    @property
    def threshold(self):
        """The lowest similarity score that counts as a pass."""
        return self.__threshold

    def score(self, answer, ideal_answer):
        """Return the 0 to 1 similarity between the answer and the ideal answer."""
        return VectorDB.compare_text(
            self.__comparable(answer), self.__comparable(ideal_answer), embedder=self.__embedder
        )

    def passes(self, score):
        """Return True when the score meets the threshold."""
        return score >= self.__threshold

    @staticmethod
    def __comparable(text):
        # Citation markers like [1] carry no meaning and would only add noise to the comparison.
        return " ".join(CitationExtractor.strip_markers(text).split())
