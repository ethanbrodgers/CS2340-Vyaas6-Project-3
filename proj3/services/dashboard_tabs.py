# Lists the pages each account role can open from the nav bar and dashboard.
from dataclasses import dataclass

from accounts.models import UserProfile


@dataclass(frozen=True)
class DashboardTab:
    """A page link with its display name, Bootstrap icon class, and URL name."""

    name: str
    icon: str
    url_name: str


class DashboardTabs:
    """Return the role-specific page tabs for a user."""

    __TODO = DashboardTab("Todo", "bi-check2-square", "todo:page")
    __LOG = DashboardTab("Log", "bi-journal-text", "admin_tools:log")
    __PERFORMANCE = DashboardTab("Performance", "bi-speedometer2", "admin_tools:performance")
    __DATABASE = DashboardTab("Database", "bi-database", "admin_tools:database")
    __CONFIG = DashboardTab("Config", "bi-gear", "admin_tools:config")
    __TESTING = DashboardTab("Testing", "bi-clipboard-check", "testing:base")
    __TABS_BY_ROLE = {
        UserProfile.USER: (__TODO,),
        UserProfile.ADMINISTRATOR: (__LOG, __PERFORMANCE, __DATABASE, __CONFIG, __TESTING),
        UserProfile.DEVELOPER: (__DATABASE, __CONFIG, __TESTING),
    }

    def for_user(self, user):
        """Return the tabs for the user's role, treating a missing profile as a User account."""
        role = (
            UserProfile.objects.filter(user=user).values_list("role", flat=True).first()
            or UserProfile.USER
        )
        return self.__TABS_BY_ROLE.get(role, ())
