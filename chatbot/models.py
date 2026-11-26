# Defines the conversation, message, and anonymized query diagnostic models.
from django.conf import settings
from django.db import models
from django.urls import reverse

from chatbot.services.question_type import QuestionType


class Chat(models.Model):
    """A conversation owned by a user or an anonymous browser session."""

    GUEST_NAME = "Guest"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chats",
        null=True,
        blank=True,
    )
    session_key = models.CharField(max_length=40, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_owned(cls, conversation_id, user):
        """Return the signed-in user's conversation, raising Chat.DoesNotExist for any other."""
        if not getattr(user, "is_authenticated", False):
            raise cls.DoesNotExist("Only signed-in users own conversations.")
        return cls.objects.get(pk=conversation_id, user=user)

    def owner_name(self):
        """Return the owning account's username, or the guest label for anonymous chats."""
        return self.user.get_username() if self.user_id else self.GUEST_NAME

    def get_history(self, limit=None):
        """Return this conversation's messages oldest first, keeping only the newest `limit`."""
        newest_first = self.messages.order_by("-created_at", "-id").values("role", "content")
        if limit is not None:
            newest_first = newest_first[:limit]
        return list(newest_first)[::-1]

    def get_latest_user_message(self):
        """Return the text of the newest user message, or None if there isn't one."""
        if self.pk is None:
            return None
        latest = (
            self.messages.filter(role=ChatMessage.Role.USER)
            .order_by("-created_at", "-id")
            .first()
        )
        return latest.content if latest else None

    def get_display_history(self):
        """Return every message oldest first, with sources and warnings, for display."""
        messages = self.messages.prefetch_related("citations")
        return [message.as_dict() for message in messages]


class ChatMessage(models.Model):
    """A user or assistant turn in a conversation."""

    SOURCES_UNAVAILABLE_WARNING = (
        "Document search was unavailable, so this answer is not based on the "
        "reference documents."
    )

    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=16, choices=Role.choices)
    content = models.TextField()
    response_time_ms = models.PositiveIntegerField(null=True, blank=True)
    sources_unavailable = models.BooleanField(default=False)
    # Set on assistant replies only; blank for user turns and replies saved before it existed.
    question_type = models.CharField(max_length=32, choices=QuestionType.choices, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def as_dict(self):
        """Return the message as the ID, role, content, sources, and warning shown in chat."""
        return {
            "id": self.pk,
            "role": self.role,
            "content": self.content,
            "sources": [citation.as_dict() for citation in self.citations.all()],
            "warning": self.SOURCES_UNAVAILABLE_WARNING if self.sources_unavailable else None,
        }

    def add_citations(self, sources):
        """Save a citation for each source, given objects with `number` and `document`."""
        Citation.objects.bulk_create(
            Citation(
                message=self,
                number=source.number,
                document=source.document,
                title=source.document.title,
            )
            for source in sources
        )


class Citation(models.Model):
    """A numbered reference from an assistant message to a document it used."""

    message = models.ForeignKey(
        ChatMessage, on_delete=models.CASCADE, related_name="citations"
    )
    # Cleared rather than deleted when the document is removed, so old replies keep the title.
    document = models.ForeignKey(
        "documents.Document",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    number = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=255)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(
                fields=["message", "number"], name="unique_citation_number_per_message"
            ),
        ]

    def as_dict(self):
        """Return the citation's number, title, and link (None if the document is gone)."""
        return {"number": self.number, "title": self.title, "url": self.__url()}

    def __url(self):
        if self.document_id is None:
            return None
        return reverse("documents:view", args=[self.document_id])


class QueryDiagnostic(models.Model):
    """Anonymized timing and outcome for one chat attempt."""

    class Outcome(models.TextChoices):
        SUCCEEDED = "succeeded", "Succeeded"
        RETRIEVAL_UNAVAILABLE = "retrieval_unavailable", "Retrieval unavailable"
        MODEL_FAILED = "model_failed", "Model failed"

    started_at = models.DateTimeField(db_index=True)
    retrieval_ms = models.PositiveIntegerField()
    generation_ms = models.PositiveIntegerField()
    total_ms = models.PositiveIntegerField(null=True, blank=True)
    outcome = models.CharField(max_length=32, choices=Outcome.choices)