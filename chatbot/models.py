# Defines the conversation and message models for the chatbot.
from django.conf import settings
from django.db import models


class Chat(models.Model):
    """A conversation owned by a user or an anonymous browser session."""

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

    def get_history(self, limit=None):
        """Return this conversation's messages oldest first, keeping only the newest `limit`."""
        newest_first = self.messages.order_by("-created_at", "-id").values("role", "content")
        if limit is not None:
            newest_first = newest_first[:limit]
        return list(newest_first)[::-1]


class ChatMessage(models.Model):
    """A user or assistant turn in a conversation."""

    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=16, choices=Role.choices)
    content = models.TextField()
    response_time_ms = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]