from accounts.models import UserProfile


class RoleAccessService:
    """Decide whether a user's account role allows access to a page or action."""

    DEVELOPER_ROLES = (UserProfile.ADMINISTRATOR, UserProfile.DEVELOPER)
    ADMINISTRATOR_ROLES = (UserProfile.ADMINISTRATOR,)

    def has_any_role(self, user, allowed_roles):
        """Return True if the user's profile role is one of the allowed roles."""
        return UserProfile.objects.filter(user=user, role__in=allowed_roles).exists()
