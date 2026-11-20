from documents.services.text_normalizer import TextNormalizer


class DocumentChunk:
    """A passage to store and the string that should be embedded."""

    def __init__(self, content, text_to_embed):
        self.content = content
        self.text_to_embed = text_to_embed


class DocumentChunker:
    """Split a document into overlapping word windows."""

    __WINDOW_WORDS = 180
    __OVERLAP_WORDS = 30

    def __init__(self, fits=None):
        # fits(text) says whether the embedder reads all of a passage; without it, word count alone decides.
        self.__fits = fits or (lambda text: True)

    def chunk(self, title, text):
        """Split a document into overlapping passages, each short enough to be embedded whole."""
        paragraphs = self.__words_by_paragraph(text)
        windows = self.__windows(paragraphs)
        return [chunk for window in windows for chunk in self.__fitted_chunks(title, window)]

    def __fitted_chunks(self, title, words):
        # Dense text such as addresses and phone numbers can pass the token limit within the word limit.
        chunk = self.__to_chunk(title, words)
        if len(words) <= 1 or self.__fits(chunk.text_to_embed):
            return [chunk]
        middle = len(words) // 2
        return self.__fitted_chunks(title, words[:middle]) + self.__fitted_chunks(title, words[middle:])

    def __words_by_paragraph(self, text):
        return [paragraph.split() for paragraph in self.__paragraphs(text)]

    @staticmethod
    def __paragraphs(text):
        return TextNormalizer().paragraphs(text)

    def __windows(self, paragraphs):
        windows = []
        current = []
        for paragraph in paragraphs:
            current = self.__add_paragraph(windows, current, paragraph)
        if current:
            windows.append(current)
        return windows

    def __add_paragraph(self, windows, current, paragraph):
        if len(paragraph) > self.__WINDOW_WORDS:
            return self.__add_long_paragraph(windows, current, paragraph)
        if self.__overflows(current, paragraph):
            windows.append(list(current))
            current = self.__starting_overlap(current, paragraph)
        return current + paragraph

    def __add_long_paragraph(self, windows, current, paragraph):
        if current:
            windows.append(list(current))
        pieces = self.__split_long_paragraph(paragraph)
        windows.extend(pieces[:-1])
        return list(pieces[-1])

    def __overflows(self, current, paragraph):
        return bool(current) and len(current) + len(paragraph) > self.__WINDOW_WORDS

    def __starting_overlap(self, current, paragraph):
        overlap = self.__overlap_tail(current)
        if len(overlap) + len(paragraph) <= self.__WINDOW_WORDS:
            return overlap
        return []

    def __split_long_paragraph(self, words):
        step = self.__WINDOW_WORDS - self.__OVERLAP_WORDS
        pieces = []
        start = 0
        while start < len(words):
            pieces.append(words[start:start + self.__WINDOW_WORDS])
            if start + self.__WINDOW_WORDS >= len(words):
                break
            start += step
        return pieces

    def __overlap_tail(self, words):
        return list(words[-self.__OVERLAP_WORDS:])

    def __to_chunk(self, title, words):
        content = " ".join(words)
        embed_title = title.strip()
        if not embed_title:
            return DocumentChunk(content, content)
        return DocumentChunk(content, f"{embed_title}\n\n{content}")
