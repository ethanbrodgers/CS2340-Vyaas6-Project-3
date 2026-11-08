# Checks the citation markers in an assistant reply against the sources it was given.
import re


class CitationExtractor:
    """Keep only [n] markers that point at a source sent to the model."""

    # Matches "[1]" or "[1, 3]" plus any spaces before it, so a removed marker leaves no gap.
    __MARKER = re.compile(r"([ \t]*)\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]")

    def __init__(self, source_set):
        self.__source_set = source_set

    def extract(self, text):
        """Return the reply with invalid markers removed and its cited sources in order."""
        cited = {}
        clean_text = self.__MARKER.sub(lambda match: self.__rewrite(match, cited), text)
        return clean_text.strip(), list(cited.values())

    @classmethod
    def strip_markers(cls, text):
        """Return the text with every citation marker removed."""
        return cls.__MARKER.sub("", text)

    def __rewrite(self, match, cited):
        valid_numbers = [
            number
            for number in self.__numbers(match)
            if self.__source_set.get(number) is not None
        ]
        for number in valid_numbers:
            cited.setdefault(number, self.__source_set.get(number))
        if not valid_numbers:
            return ""
        return f"{match.group(1)}[{', '.join(str(number) for number in valid_numbers)}]"

    @staticmethod
    def __numbers(match):
        numbers = (int(part) for part in match.group(2).split(","))
        return list(dict.fromkeys(numbers))
