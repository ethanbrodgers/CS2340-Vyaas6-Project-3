from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import render

from accounts.models import UserProfile


def __render_page(request, template_name, allowed_roles):
    has_access = UserProfile.objects.filter(
        user=request.user,
        role__in=allowed_roles,
    ).exists()
    if not has_access:
        return HttpResponseForbidden()
    return render(request, template_name)


@login_required
def log_page(request):
    """Render the log page for Administrator-role accounts."""
    return __render_page(request, "admin/log.html", [UserProfile.ADMINISTRATOR])


@login_required
def performance_page(request):
    """Render the performance page for Administrator-role accounts."""
    return __render_page(request, "admin/performance.html", [UserProfile.ADMINISTRATOR])


@login_required
def database_page(request):
    """Render the database page for Administrator and Developer accounts."""
    return __render_page(
        request,
        "admin/database.html",
        [UserProfile.ADMINISTRATOR, UserProfile.DEVELOPER],
    )


@login_required
def config_page(request):
    """Render the configuration page for Administrator and Developer accounts."""
    return __render_page(
        request,
        "admin/config.html",
        [UserProfile.ADMINISTRATOR, UserProfile.DEVELOPER],
    )