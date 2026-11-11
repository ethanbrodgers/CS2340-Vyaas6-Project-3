import re


class TextNormalizer:
    """Clean up stray whitespace in document text while keeping paragraph breaks."""

    PARAGRAPH_BREAK = "\n\n"

    def normalize(self, text):
        """Trim the ends, drop trailing spaces on each line, and reduce blank-line runs to one."""
        unified = self.__unify_line_endings(text)
        trimmed_lines = self.__strip_line_ends(unified)
        collapsed = re.sub(r"\n{3,}", self.PARAGRAPH_BREAK, trimmed_lines)
        return collapsed.strip()

    def paragraphs(self, text):
        """Return the non-empty paragraphs of the text, split on blank lines."""
        normalized = self.normalize(text)
        if not normalized:
            return []
        return normalized.split(self.PARAGRAPH_BREAK)

    @staticmethod
    def __unify_line_endings(text):
        return text.replace("\r\n", "\n").replace("\r", "\n")

    @staticmethod
    def __strip_line_ends(text):
        return "\n".join(line.rstrip() for line in text.split("\n"))
