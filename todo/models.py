import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class TodoList(models.Model):
    """A user's todo list created from one list of actions in a chat reply."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="todo_lists"
    )
    title = models.CharField(max_length=255)
    # The assistant reply the list came from; lists saved before this link existed have none.
    message = models.ForeignKey(
        "chatbot.ChatMessage",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="created_todo_lists",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def completed_count(self):
        """Return how many tasks in the list are done, using prefetched items when present."""
        return sum(1 for item in self.items.all() if item.complete)

    def progress_percent(self):
        """Return the share of done tasks as a whole-number percent."""
        total = len(self.items.all())
        return round(100 * self.completed_count() / total) if total else 0


class TodoItem(models.Model):
    """One task in a todo list."""

    class Priority(models.TextChoices):
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    todo_list = models.ForeignKey(TodoList, on_delete=models.CASCADE, related_name="items")
    name = models.CharField(max_length=255)
    priority = models.CharField(
        max_length=10, choices=Priority.choices, default=Priority.MEDIUM
    )
    complete = models.BooleanField(default=False)
    # The assistant reply that marked the task done; empty when the user checked it by hand.
    completed_by = models.ForeignKey(
        "chatbot.ChatMessage",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="completed_todo_items",
    )
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position"]

    def toggle(self):
        """Flip whether the task is done by hand and save it."""
        self.complete = not self.complete
        self.completed_by = None
        self.save(update_fields=["complete", "completed_by"])

    def mark_done(self, message):
        """Mark the task done on behalf of an assistant reply and save it."""
        self.complete = True
        self.completed_by = message
        self.save(update_fields=["complete", "completed_by"])


class TodoReplyCheck(models.Model):
    """Whether the todo work for one assistant reply is still running, finished, or failed."""

    # A check still pending after this long was interrupted, such as by a server restart.
    PENDING_TIMEOUT = timedelta(minutes=2)

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    message = models.OneToOneField(
        "chatbot.ChatMessage", on_delete=models.CASCADE, related_name="todo_check"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    def is_in_progress(self):
        """Return whether the reply's todo work may still finish."""
        if self.status != self.Status.PENDING:
            return False
        return timezone.now() - self.created_at < self.PENDING_TIMEOUT

    def finish(self, status):
        """Save the outcome of the reply's todo work."""
        self.status = status
        self.save(update_fields=["status"])
