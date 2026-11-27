from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from settings.services.user_settings_service import UserSettingsService


@login_required
@require_http_methods(["GET", "POST"])
def settings_page(request):
    """Show this account's settings and save a valid change."""
    service = UserSettingsService()
    posted = request.POST if request.method == "POST" else None
    form = service.form_for(request.user, posted)
    if posted is not None and form.is_valid():
        service.save(form)
        messages.success(request, "Settings saved.")
        return redirect("settings:page")
    return render(request, "settings/settings.html", {"form": form})
