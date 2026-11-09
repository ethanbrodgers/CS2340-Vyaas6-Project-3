from django.conf import settings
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

    @classmethod
    def get_viewable(cls, document_id, user):
        """Return the citable document if the user may see it, else raise DoesNotExist."""
        document = cls.objects.get(pk=document_id, citable=True)
        if not document.available_to(user):
            raise cls.DoesNotExist
        return document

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
        """Raise until a page exists for this document."""
        raise NotImplementedError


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
        """Return True when this memory belongs to the authenticated user."""
        if not getattr(user, "is_authenticated", False):
            return False
        return user.pk == self.user_id

    def save(self, *args, **kwargs):
        self.citable = False
        super().save(*args, **kwargs)


class Fragment(models.Model):
    """One passage of a document and the vector used to retrieve it."""

    content = models.TextField()
    vectorization = models.JSONField()
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name="fragments",
    )
