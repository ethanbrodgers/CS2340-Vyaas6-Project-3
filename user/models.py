import uuid

from django.db import models


class TodoItem(models.Model):
    """Represent a todo item and its child items."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    label = models.CharField(max_length=255)
    complete = models.BooleanField(default=False)
    children = models.ManyToManyField(
        "self",
        blank=True,
        symmetrical=False,
        related_name="parents",
    )