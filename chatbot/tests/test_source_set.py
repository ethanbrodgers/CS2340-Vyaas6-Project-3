# Verifies how retrieved fragments become numbered sources.
from django.test import SimpleTestCase

from chatbot.services.source_set import SourceSet
from chatbot.tests.support import stub_fragment as fragment


class SourceSetTests(SimpleTestCase):
    def test_numbers_documents_in_retrieval_order_and_groups_passages(self):
        source_set = SourceSet([fragment(7, "a"), fragment(3, "b"), fragment(7, "c")])

        sources = source_set.sources
        self.assertEqual([source.number for source in sources], [1, 2])
        self.assertEqual([source.document.pk for source in sources], [7, 3])
        self.assertEqual(sources[0].passages, ["a", "c"])

    def test_non_citable_passages_are_background_only(self):
        source_set = SourceSet([fragment(1, "hidden", citable=False), fragment(2, "shown")])

        self.assertEqual(source_set.background, ["hidden"])
        self.assertEqual(source_set.get(1).document.pk, 2)
        self.assertIsNone(source_set.get(2))

    def test_get_rejects_out_of_range_numbers(self):
        source_set = SourceSet([fragment(1, "a")])

        self.assertIsNone(source_set.get(0))
        self.assertIsNone(source_set.get(5))

    def test_unavailable_set_is_empty(self):
        source_set = SourceSet.unavailable()

        self.assertFalse(source_set.available)
        self.assertTrue(source_set.is_empty())
