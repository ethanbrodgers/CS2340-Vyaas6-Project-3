import uuid

from django.conf import settings
from django.db import models


class TodoList(models.Model):
    """A user's todo list created from one list of actions in a chat reply."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="todo_lists"
    )
    title = models.CharField(max_length=255)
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
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position"]

    def toggle(self):
        """Flip whether the task is done and save it."""
        self.complete = not self.complete
        self.save(update_fields=["complete"])
