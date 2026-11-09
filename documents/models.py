from django.db import models


class Document(models.Model):
    """A body of text that can be split into retrievable fragments."""

    title = models.CharField(max_length=255)
    text = models.TextField(blank=True)
    citable = models.BooleanField(default=True)
    # Empty for documents added before this field existed.
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    def doc_type_label(self):
        """Return the label shown for this document type."""
        raise NotImplementedError

    def get_view_link(self):
        """Return the address of the page for this document."""
        raise NotImplementedError

    def available_to(self, user):
        """Return True if this document is available to the user."""
        return True

    def specific(self):
        """Return this document as its most specific type, such as a TextDocument."""
        for relation in self._meta.related_objects:
            if getattr(relation, "parent_link", False):
                child = getattr(self, relation.get_accessor_name(), None)
                if child is not None:
                    return child.specific()
        return self

    @classmethod
    def delete_all(cls):
        """Delete every document and its fragments."""
        cls.objects.all().delete()


class TextDocument(Document):
    """A document stored as raw text."""

    def doc_type_label(self):
        """Return the label shown for a text document."""
        return "Text"

    def get_view_link(self):
        """Raise until a page exists for this document."""
        raise NotImplementedError


class Fragment(models.Model):
    """One passage of a document and the vector used to retrieve it."""

    content = models.TextField()
    vectorization = models.JSONField()
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name="fragments",
    )
