from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class DocumentRow:
    """One document as shown in the document management table."""

    id: int
    title: str
    type_label: str
    passage_count: int
    created_at: datetime | None
    # The PDF's file name or the web page's address; empty for plain text documents.
    source: str = ""

    @property
    def is_ready(self):
        """Return True when the document has passages the chatbot can search."""
        return self.passage_count > 0
