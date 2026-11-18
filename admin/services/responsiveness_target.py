# The chatbot's responsiveness requirement, from the saved goal and settings.
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from admin.models import ResponseTimeTarget


@dataclass(frozen=True)
class ResponsivenessTarget:
    """How fast answers must arrive, how often, and how many attempts may fail."""

    response_ms: int
    response_percent: float
    max_failure_percent: float

    @classmethod
    def current(cls):
        """Build the target from the administrator's saved goal, falling back to settings."""
        target = cls(
            response_ms=ResponseTimeTarget.saved_ms() or settings.CHATBOT_RESPONSE_TARGET_MS,
            response_percent=settings.CHATBOT_RESPONSE_TARGET_PERCENT,
            max_failure_percent=settings.CHATBOT_MAX_FAILURE_PERCENT,
        )
        target.__validate()
        return target

    def __validate(self):
        if self.response_ms <= 0:
            raise ImproperlyConfigured("CHATBOT_RESPONSE_TARGET_MS must be greater than 0.")
        for name, value in (
            ("CHATBOT_RESPONSE_TARGET_PERCENT", self.response_percent),
            ("CHATBOT_MAX_FAILURE_PERCENT", self.max_failure_percent),
        ):
            if not 0 <= value <= 100:
                raise ImproperlyConfigured(f"{name} must be between 0 and 100.")
