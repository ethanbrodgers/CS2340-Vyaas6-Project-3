from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import render

from proj3.services.role_access_service import RoleAccessService


def __render_testing_page(request, template_name):
    if not RoleAccessService().has_any_role(request.user, RoleAccessService.DEVELOPER_ROLES):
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
