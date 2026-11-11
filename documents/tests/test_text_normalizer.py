from django.test import SimpleTestCase

from documents.services.text_normalizer import TextNormalizer


class TextNormalizerTests(SimpleTestCase):
    def test_strips_whitespace_from_beginning_and_end(self):
        self.assertEqual(TextNormalizer().normalize("  \n\n Hello world \n\t "), "Hello world")

    def test_collapses_runs_of_blank_lines_to_one_paragraph_break(self):
        text = "First paragraph.\n\n\n\n\nSecond paragraph."

        self.assertEqual(TextNormalizer().normalize(text), "First paragraph.\n\nSecond paragraph.")

    def test_lines_with_only_spaces_count_as_blank(self):
        text = "First paragraph.\n   \n\t\n  \nSecond paragraph."

        self.assertEqual(TextNormalizer().normalize(text), "First paragraph.\n\nSecond paragraph.")

    def test_removes_trailing_spaces_but_keeps_single_line_breaks_and_indentation(self):
        text = "- item one   \n  - nested item\t\n- item two"

        self.assertEqual(
            TextNormalizer().normalize(text),
            "- item one\n  - nested item\n- item two",
        )

    def test_windows_line_endings_are_converted(self):
        text = "First.\r\n\r\n\r\nSecond.\r\nThird."

        self.assertEqual(TextNormalizer().normalize(text), "First.\n\nSecond.\nThird.")

    def test_paragraphs_splits_on_blank_lines(self):
        text = "\n One \n  \n\n\n Two\nstill two \n"

        self.assertEqual(TextNormalizer().paragraphs(text), ["One", " Two\nstill two"])

    def test_paragraphs_of_whitespace_is_empty(self):
        self.assertEqual(TextNormalizer().paragraphs("  \n\t\n "), [])
