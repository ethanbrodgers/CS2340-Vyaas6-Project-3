# Defines the stored chatbot tests shared by every Administrator and Developer.
from django.conf import settings
from django.db import models


class ChatTest(models.Model):
    """A question for the chatbot and the answer a person expects it to give."""

    MAX_NAME_LENGTH = 120

    name = models.CharField(max_length=MAX_NAME_LENGTH)
    question = models.TextField()
    ideal_answer = models.TextField()
    # Kept when the author's account is deleted, since tests are shared.
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]

    def as_dict(self):
        """Return the test's ID, name, question, and ideal answer for the Testing pages."""
        return {
            "id": self.pk,
            "name": self.name,
            "question": self.question,
            "ideal_answer": self.ideal_answer,
        }
