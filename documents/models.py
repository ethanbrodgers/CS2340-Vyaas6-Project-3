from urllib.parse import urlsplit, urlunsplit

from django.conf import settings
from django.db import models
from django.urls import reverse

from documents.services.text_normalizer import TextNormalizer
from settings.models import UserSettings


class Document(models.Model):
    """A body of text that can be split into retrievable fragments."""

    title = models.CharField(max_length=255)
    text = models.TextField(blank=True)
    # Empty for documents added before this field existed.
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    def doc_type_label(self):
        """Return the label shown for this document type."""
        specific = self.__specific_excl_self()
        if specific is None:
            raise NotImplementedError
        return specific.doc_type_label()

    def get_view_link(self):
        """Return the address of the page for this document."""
        specific = self.__specific_excl_self()
        if specific is None:
            raise NotImplementedError
        return specific.get_view_link()

    def available_to(self, user):
        """Return True if this document is available to the user."""
        specific = self.__specific_excl_self()
        if specific is None:
            return True
        return specific.available_to(user)

    def is_memory(self):
        """Return True if this document is a fact remembered about one user."""
        specific = self.__specific_excl_self()
        if specific is None:
            return False
        return specific.is_memory()

    @classmethod
    def get_viewable(cls, document_id, user):
        """Return the document as its specific type if the user may see its page, else raise DoesNotExist."""
        document = cls.objects.get(pk=document_id)
        if document.is_memory() or not document.available_to(user):
            raise cls.DoesNotExist
        return document.__specific()

    @classmethod
    def reference_documents(cls):
        """Return the shared knowledge base documents, leaving out private chat memories."""
        return Document.objects.filter(memorydocument__isnull=True)

    @classmethod
    def delete_all(cls):
        """Delete every document and its fragments."""
        cls.objects.all().delete()

    def __specific_excl_self(self):
        specific = self.__specific()
        if specific.__class__ is self.__class__:
            return None
        return specific

    def __specific(self):
        current = self
        child = current.__child_row()
        while child is not None and child is not current:
            current = child
            child = current.__child_row()
        return current

    def __child_row(self):
        for subclass in self.__class__.__subclasses__():
            if not self.__is_stored_subclass(subclass):
                continue
            child = self.__linked_child(subclass)
            if child is not None:
                return child
        return None

    @staticmethod
    def __is_stored_subclass(subclass):
        meta = getattr(subclass, "_meta", None)
        return meta is not None and not meta.abstract and not meta.proxy

    def __linked_child(self, subclass):
        link = subclass._meta.parents.get(self.__class__)
        if link is None:
            return None
        accessor = link.remote_field.get_accessor_name()
        try:
            return getattr(self, accessor)
        except (subclass.DoesNotExist, AttributeError):
            return None


class TextDocument(Document):
    """A document stored as raw text."""

    def doc_type_label(self):
        """Return the label shown for a text document."""
        return "Text"

    def get_view_link(self):
        """Return the address of the page that shows this document's text."""
        return reverse("documents:text", args=[self.pk])

    @classmethod
    def plain_documents(cls):
        """Return the text documents that are not PDFs or web pages."""
        return TextDocument.objects.filter(pdfdocument__isnull=True, webdocument__isnull=True)

    def save(self, *args, **kwargs):
        """Clean up stray whitespace in the text before saving."""
        self.text = TextNormalizer().normalize(self.text)
        super().save(*args, **kwargs)


class PdfDocument(TextDocument):
    """A text document whose text was taken from an uploaded PDF file."""

    original_filename = models.CharField(max_length=255)
    # SHA-256 of the uploaded file, so the same PDF cannot be added twice.
    content_hash = models.CharField(max_length=64, unique=True)

    def doc_type_label(self):
        """Return the label shown for a PDF document."""
        return "PDF"


class WebDocument(TextDocument):
    """A text document whose text was taken from a public web page."""

    MAX_URL_LENGTH = 2048

    source_url = models.URLField(max_length=MAX_URL_LENGTH, unique=True)

    def doc_type_label(self):
        """Return the label shown for a web page document."""
        return "Web page"

    @staticmethod
    def normalize_url(url):
        """Return the address in the form used to spot the same page added twice."""
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
        if ":" in host:
            host = f"[{host}]"
        if parts.port is not None and parts.port != WebDocument.__default_port(parts.scheme):
            host = f"{host}:{parts.port}"
        return urlunsplit((parts.scheme.lower(), host, parts.path or "/", parts.query, ""))

    @staticmethod
    def __default_port(scheme):
        return {"http": 80, "https": 443}.get(scheme.lower())


class MemoryDocument(Document):
    """A succinct fact remembered about one user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_documents",
    )

    def doc_type_label(self):
        """Return the label shown for a chat memory document."""
        return "Chat Memory"

    def get_view_link(self):
        """Raise because memory documents are not cited."""
        raise NotImplementedError

    def available_to(self, user):
        """Return True when this memory belongs to the account and chat memory is on."""
        if not self.__owned_by(user):
            return False
        return self.__memory_is_enabled(user)

    def __owned_by(self, user):
        if not getattr(user, "is_authenticated", False):
            return False
        return user.pk == self.user_id

    @staticmethod
    def __memory_is_enabled(user):
        return UserSettings.memory_enabled_for(user)

    def is_memory(self):
        """Return True because this document is a chat memory."""
        return True


class Fragment(models.Model):
    """One passage of a document and the vector used to retrieve it."""

    content = models.TextField()
    vectorization = models.JSONField()
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name="fragments",
    )
