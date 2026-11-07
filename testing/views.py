from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import render

from accounts.models import UserProfile


def __render_testing_page(request, template_name):
    allowed_roles = [UserProfile.ADMINISTRATOR, UserProfile.DEVELOPER]
    has_access = UserProfile.objects.filter(
        user=request.user,
        role__in=allowed_roles,
    ).exists()
    if not has_access:
        return HttpResponseForbidden()
    return render(request, template_name)


@login_required
def test_base(request):
    """Render the Testing hub for Administrator and Developer accounts."""
    return __render_testing_page(request, "testing/testBase.html")


@login_required
def edit_page(request):
    """Render the Testing Edit page for Administrator and Developer accounts."""
    return __render_testing_page(request, "testing/edit.html")


@login_required
def run_page(request):
    """Render the Testing Run page for Administrator and Developer accounts."""
    return __render_testing_page(request, "testing/run.html")