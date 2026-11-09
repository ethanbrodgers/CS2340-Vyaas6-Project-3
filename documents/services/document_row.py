from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentRow:
    """One document as shown in the document management table."""

    id: int
    title: str
    type_label: str
    citable: bool
    passage_count: int

    @property
    def is_ready(self):
        """Return True when the document has passages the chatbot can search."""
        return self.passage_count > 0
