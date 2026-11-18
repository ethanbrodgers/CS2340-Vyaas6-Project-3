# Groups retrieved fragments into numbered sources the assistant can cite.


class Source:
    """A numbered, citable document and the passages retrieved from it."""

    def __init__(self, number, document):
        self.number = number
        self.document = document
        self.passages = []


class SourceSet:
    """The reference material found for one user message."""

    def __init__(self, fragments, available=True):
        self.__available = available
        self.__sources = []
        self.__background = []
        self.__group(fragments)

    @classmethod
    def unavailable(cls):
        """Return an empty set that records document search could not run."""
        return cls([], available=False)

    @property
    def available(self):
        """True when document search ran, even if nothing matched."""
        return self.__available

    @property
    def sources(self):
        """Citable sources in the order they were first retrieved."""
        return list(self.__sources)

    @property
    def background(self):
        """Passages from the user's chat memories, which inform answers but are never cited."""
        return list(self.__background)

    def is_empty(self):
        """Return True when there are no passages of either kind."""
        return not self.__sources and not self.__background

    def get(self, number):
        """Return the source with this number, or None if there isn't one."""
        if 1 <= number <= len(self.__sources):
            return self.__sources[number - 1]
        return None

    def __group(self, fragments):
        by_document = {}
        for fragment in fragments:
            if fragment.document.is_memory():
                self.__background.append(fragment.content)
                continue
            if fragment.document_id not in by_document:
                by_document[fragment.document_id] = self.__new_source(fragment.document)
            by_document[fragment.document_id].passages.append(fragment.content)

    def __new_source(self, document):
        source = Source(len(self.__sources) + 1, document)
        self.__sources.append(source)
        return source
