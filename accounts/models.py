from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    """Store a user's selected account role."""

    USER = "user"
    ADMINISTRATOR = "administrator"
    DEVELOPER = "developer"
    ROLE_CHOICES = [
        (USER, "User"),
        (ADMINISTRATOR, "Administrator"),
        (DEVELOPER, "Developer"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=USER)

    def dashboard_title(self):
        """Return the dashboard heading for this profile's role."""
        if self.role == self.ADMINISTRATOR:
            return "Admin Dashboard"
        if self.role == self.DEVELOPER:
            return "Developer Dashboard"
        return "Dashboard"