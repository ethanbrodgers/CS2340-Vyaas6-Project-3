from django.conf import settings
from django.db import models


class ResponseTimeTarget(models.Model):
    """The site-wide response time goal an administrator set on the Performance page."""

    SINGLETON_ID = 1

    response_ms = models.PositiveIntegerField()
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def saved_ms(cls):
        """Return the saved goal in milliseconds, or None if no administrator has set one."""
        return (
            cls.objects.filter(pk=cls.SINGLETON_ID)
            .values_list("response_ms", flat=True)
            .first()
        )

    @classmethod
    def save_ms(cls, response_ms, user):
        """Store a new goal, replacing the previous one."""
        target, _ = cls.objects.update_or_create(
            pk=cls.SINGLETON_ID,
            defaults={"response_ms": response_ms, "updated_by": user},
        )
        return target
