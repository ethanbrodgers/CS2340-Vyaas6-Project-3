# Adds shared values to every template context.
from proj3.services.dashboard_tabs import DashboardTabs


def nav_tabs(request):
    """Add the signed-in user's role-specific page tabs as `nav_tabs`."""
    if not request.user.is_authenticated:
        return {}
    return {"nav_tabs": DashboardTabs().for_user(request.user)}
