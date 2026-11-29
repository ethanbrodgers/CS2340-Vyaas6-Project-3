from settings.forms import UserSettingsForm
from settings.models import UserSettings


class UserSettingsService:
    """Load and save the preferences for one account."""

    def form_for(self, user, data=None):
        """Return the settings form, bound to submitted data when it is present."""
        return UserSettingsForm(data, instance=self.for_user(user))

    def save(self, form):
        """Save a valid settings form and return the stored row."""
        return form.save()

    def for_user(self, user):
        """Return this account's settings, creating the default row on first use."""
        row, _created = UserSettings.objects.get_or_create(
            user=user,
            defaults={"display_name": user.get_username()},
        )
        return row

    @staticmethod
    def text_size_for(user):
        """Return the saved text size, or medium when this account has no row."""
        if not getattr(user, "is_authenticated", False):
            return UserSettings.MEDIUM
        stored = UserSettingsService.__stored_text_size(user)
        return stored or UserSettings.MEDIUM

    @staticmethod
    def __stored_text_size(user):
        return (
            UserSettings.objects.filter(user=user).values_list("text_size", flat=True).first()
        )
