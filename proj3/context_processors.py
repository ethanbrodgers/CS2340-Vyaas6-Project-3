# Adds shared values to every template context.
from proj3.services.dashboard_tabs import DashboardTabs
from settings.services.user_settings_service import UserSettingsService


def nav_tabs(request):
    """Add the signed-in user's role-specific page tabs as `nav_tabs`."""
    if not request.user.is_authenticated:
        return {}
    return {"nav_tabs": DashboardTabs().for_user(request.user)}


def text_size(request):
    """Add the signed-in user's text size as `text_size`."""
    user = getattr(request, "user", None)
    return {"text_size": UserSettingsService.text_size_for(user)}
