from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from proj3.services.auth_service import AuthService


def login_view(request):
    """Show the login form and authenticate submitted credentials."""
    if request.user.is_authenticated:
        route = AuthService().get_landing_route(request.user)
        return redirect(route)
    auth_service = AuthService()
    if request.method == "POST":
        form = auth_service.authenticate(request, request.POST)
        if form.is_valid():
            route = auth_service.get_landing_route(request.user)
            return redirect(route)
    else:
        form = auth_service.get_login_form(request)
    return render(request, "auth.html", {"form": form})


def signup(request):
    """Create an account and return new users to the login page."""
    if request.user.is_authenticated:
        route = AuthService().get_landing_route(request.user)
        return redirect(route)
    auth_service = AuthService()
    if request.method == "POST":
        form = auth_service.register(request.POST)
        if form.is_valid():
            messages.success(request, "Account created. You can now log in.")
            return redirect("login")
    else:
        form = auth_service.get_signup_form()
    return render(request, "signup.html", {"form": form})


@login_required
def dashboard(request):
    """Render the signed-in user's dashboard."""
    profile = AuthService().get_profile(request.user)
    if profile.role == "user":
        return redirect("chatbot:page")
    return render(request, "dashboard.html", {"profile": profile})


@login_required
@require_POST
def logout_view(request):
    """End the signed-in user's session."""
    AuthService().logout(request)
    return redirect("login")