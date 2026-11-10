# Verifies the in-memory table of fragment vectors.
from django.test import TestCase

from documents.models import Fragment
from documents.services.fragment_index import FragmentIndex
from documents.tests.support import save_text_document


class FragmentIndexTests(TestCase):
    def setUp(self):
        self.document = save_text_document("Guide", "Text")
        self.index = FragmentIndex()

    def __save(self, vector):
        return Fragment.objects.create(document=self.document, content="x", vectorization=vector)

    def test_ranks_by_score_and_drops_weak_matches(self):
        weak = self.__save([0.1, 0.0])
        best = self.__save([1.0, 0.0])
        middle = self.__save([0.6, 0.8])

        ranked = self.index.rank([1.0, 0.0], minimum_score=0.5)

        self.assertEqual(ranked, [best.pk, middle.pk])
        self.assertNotIn(weak.pk, ranked)

    def test_empty_when_no_fragments(self):
        self.assertTrue(self.index.is_empty())
        self.assertEqual(self.index.rank([1.0, 0.0], minimum_score=0.0), [])

    def test_notices_fragments_added_after_first_search(self):
        first = self.__save([1.0, 0.0])
        self.index.rank([1.0, 0.0], minimum_score=0.0)

        second = self.__save([0.0, 1.0])

        self.assertEqual(self.index.rank([0.0, 1.0], minimum_score=0.5), [second.pk])
        self.assertIn(first.pk, self.index.rank([1.0, 0.0], minimum_score=0.5))

    def test_notices_deleted_fragments(self):
        fragment = self.__save([1.0, 0.0])
        self.index.rank([1.0, 0.0], minimum_score=0.0)

        fragment.delete()

        self.assertTrue(self.index.is_empty())

    def test_mismatched_vector_lengths_fail_loudly(self):
        self.__save([1.0, 0.0])
        self.__save([1.0, 0.0, 0.0])

        with self.assertRaises(ValueError):
            self.index.rank([1.0, 0.0], minimum_score=0.0)
