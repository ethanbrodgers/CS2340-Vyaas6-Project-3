from dataclasses import dataclass

from django.db.models import Q


@dataclass(frozen=True)
class DocumentFilters:
    """Search text, document type, and status used to narrow the document list."""

    TYPE_CHOICES = (("text", "Text"), ("pdf", "PDF"), ("web", "Web page"))
    STATUS_CHOICES = (("ready", "Ready"), ("not_ready", "Not ready"))
    __TYPE_QUERIES = {
        "text": Q(
            textdocument__isnull=False,
            textdocument__pdfdocument__isnull=True,
            textdocument__webdocument__isnull=True,
        ),
        "pdf": Q(textdocument__pdfdocument__isnull=False),
        "web": Q(textdocument__webdocument__isnull=False),
    }
    __STATUS_QUERIES = {"ready": Q(passage_total__gt=0), "not_ready": Q(passage_total=0)}

    query: str = ""
    type_key: str = ""
    status_key: str = ""

    @property
    def is_active(self):
        """Return True when any search text or filter is set."""
        return bool(self.query or self.type_key or self.status_key)

    def apply(self, documents):
        """Return the documents that match, given a queryset annotated with `passage_total`."""
        if self.query:
            documents = documents.filter(self.__search_query())
        if self.type_key:
            documents = documents.filter(self.__TYPE_QUERIES[self.type_key])
        if self.status_key:
            documents = documents.filter(self.__STATUS_QUERIES[self.status_key])
        return documents

    def description(self):
        """Return the active search and filters as a short phrase, such as 'Type: PDF'."""
        parts = []
        if self.query:
            parts.append(f'"{self.query}"')
        if self.type_key:
            parts.append(f"Type: {dict(self.TYPE_CHOICES)[self.type_key]}")
        if self.status_key:
            parts.append(f"Status: {dict(self.STATUS_CHOICES)[self.status_key]}")
        return ", ".join(parts)

    def __search_query(self):
        return (
            Q(title__icontains=self.query)
            | Q(textdocument__pdfdocument__original_filename__icontains=self.query)
            | Q(textdocument__webdocument__source_url__icontains=self.query)
        )
