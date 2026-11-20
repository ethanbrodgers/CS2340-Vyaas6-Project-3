from django.test import SimpleTestCase

from documents.services.document_chunker import DocumentChunker


class DocumentChunkerTests(SimpleTestCase):
    def test_short_text_is_one_chunk(self):
        chunks = DocumentChunker().chunk("Title", "Hello world")

        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].content, "Hello world")
        self.assertEqual(chunks[0].text_to_embed, "Title\n\nHello world")

    def test_long_text_overlaps_by_thirty_words(self):
        words = [f"w{index}" for index in range(400)]
        chunks = DocumentChunker().chunk("Title", " ".join(words))
        first = chunks[0].content.split()
        second = chunks[1].content.split()

        self.assertGreater(len(chunks), 1)
        self.assertEqual(len(first), 180)
        self.assertEqual(first[-30:], second[:30])

    def test_passage_too_long_for_the_embedder_is_split_until_it_fits(self):
        words = [f"w{index}" for index in range(180)]
        fits = lambda text: len(text.split()) <= 51
        chunks = DocumentChunker(fits).chunk("Title", " ".join(words))

        self.assertEqual(len(chunks), 4)
        self.assertTrue(all(fits(chunk.text_to_embed) for chunk in chunks))
        self.assertEqual(" ".join(chunk.content for chunk in chunks).split(), words)

    def test_without_a_limit_word_windows_are_unchanged(self):
        words = " ".join(f"w{index}" for index in range(400))

        self.assertEqual(
            [chunk.content for chunk in DocumentChunker().chunk("Title", words)],
            [chunk.content for chunk in DocumentChunker(lambda text: True).chunk("Title", words)],
        )

    def test_paragraph_break_is_preferred_over_one_long_window(self):
        first = " ".join(f"a{index}" for index in range(100))
        second = " ".join(f"b{index}" for index in range(100))
        chunks = DocumentChunker().chunk("Title", f"{first}\n\n{second}")
        first_words = chunks[0].content.split()
        second_words = chunks[1].content.split()

        self.assertEqual(len(chunks), 2)
        self.assertEqual(len(first_words), 100)
        self.assertLessEqual(len(second_words), 180)
        self.assertEqual(second_words[:30], first_words[-30:])
        self.assertEqual(second_words[-1], "b99")
