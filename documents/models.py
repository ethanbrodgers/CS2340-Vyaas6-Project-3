from django.db import models


class Document(models.Model):
    """A body of text that can be split into retrievable fragments."""

    title = models.CharField(max_length=255)
    text = models.TextField(blank=True)
    citable = models.BooleanField(default=True)

    def doc_type_label(self):
        """Return the label shown for this document type."""
        raise NotImplementedError

    def get_view_link(self):
        """Return the address of the page for this document."""
        raise NotImplementedError

    def available_to(self, user):
        """Return True if this document is available to the user."""
        return True

    @classmethod
    def get_viewable(cls, document_id, user):
        """Return the citable document if the user may see it, else raise DoesNotExist."""
        document = cls.objects.get(pk=document_id, citable=True)
        if not document.available_to(user):
            raise cls.DoesNotExist
        return document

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
