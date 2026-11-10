# Verifies that citation markers in replies are checked against the sources sent.
from django.test import SimpleTestCase

from chatbot.services.citation_extractor import CitationExtractor
from chatbot.tests.support import stub_fragment as fragment
from chatbot.services.source_set import SourceSet


class CitationExtractorTests(SimpleTestCase):
    def setUp(self):
        self.extractor = CitationExtractor(SourceSet([fragment(10, "a"), fragment(20, "b")]))

    def test_keeps_valid_markers_in_order_of_first_use(self):
        text, sources = self.extractor.extract("First [2]. Second [1][2].")

        self.assertEqual(text, "First [2]. Second [1][2].")
        self.assertEqual([source.number for source in sources], [2, 1])

    def test_removes_markers_for_unknown_sources(self):
        text, sources = self.extractor.extract("Made up [3]. Real [1, 4].")

        self.assertEqual(text, "Made up. Real [1].")
        self.assertEqual([source.number for source in sources], [1])

    def test_removing_a_marker_keeps_line_breaks(self):
        text, _ = self.extractor.extract("One.\n\n[5] Two.")

        self.assertEqual(text, "One.\n\n Two.")

    def test_no_sources_means_every_marker_is_removed(self):
        text, sources = CitationExtractor(SourceSet.unavailable()).extract("Answer [1].")

        self.assertEqual((text, sources), ("Answer.", []))

    def test_strip_markers_removes_all_markers(self):
        self.assertEqual(CitationExtractor.strip_markers("A [1]. B [2, 3]."), "A. B.")

    def test_ignores_bracketed_years(self):
        text, _ = self.extractor.extract("Updated in [2024].")

        self.assertEqual(text, "Updated in [2024].")
