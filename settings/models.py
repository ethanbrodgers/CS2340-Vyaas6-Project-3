from django.conf import settings
from django.db import models


class UserSettings(models.Model):
    """Preferences for how the assistant addresses one account and how pages look."""

    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"
    TEXT_SIZE_CHOICES = [
        (SMALL, "Small"),
        (MEDIUM, "Medium"),
        (LARGE, "Large"),
    ]

    TO_THE_POINT = "to_the_point"
    AVERAGE = "average"
    DETAILED = "detailed"
    RESPONSE_LENGTH_CHOICES = [
        (TO_THE_POINT, "To the point"),
        (AVERAGE, "Average"),
        (DETAILED, "Detailed"),
    ]
    __SENTENCE_CAPS = {
        TO_THE_POINT: 6,
        AVERAGE: 10,
        DETAILED: 20,
    }

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="user_settings",
    )
    display_name = models.CharField("Display name", max_length=150)
    chat_memory = models.BooleanField("Chat memory", default=True)
    text_size = models.CharField(
        "Text size",
        max_length=10,
        choices=TEXT_SIZE_CHOICES,
        default=MEDIUM,
    )
    response_length = models.CharField(
        "Response length",
        max_length=20,
        choices=RESPONSE_LENGTH_CHOICES,
        default=AVERAGE,
    )

    def address_instruction(self):
        """Return the system-prompt line for how to address this account."""
        return (
            f'When you address the user by name, call them "{self.display_name}". '
            "That name is only what to call them."
        )

    def length_instruction(self):
        """Return the system-prompt line for this account's response length."""
        return self.length_instruction_for(self.response_length)

    @classmethod
    def length_instruction_for(cls, response_length):
        """Return the system-prompt line for one response-length choice."""
        cap = cls.__SENTENCE_CAPS[response_length]
        return (
            f"Write at most {cap} sentences in the part of the reply the user reads. "
            "The <places> tag, when you include it, does not count toward that limit."
        )

    @classmethod
    def memory_enabled_for(cls, user):
        """Return whether this account saves and receives chat memory."""
        if not getattr(user, "is_authenticated", False):
            return False
        stored = (
            cls.objects.filter(user=user).values_list("chat_memory", flat=True).first()
        )
        if stored is None:
            return True
        return stored
