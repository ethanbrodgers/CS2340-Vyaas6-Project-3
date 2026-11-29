from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction

from accounts.forms import SignupForm
from accounts.models import UserProfile
from settings.services.user_settings_service import UserSettingsService


class AuthService:
    """Coordinate account creation and session authentication."""

    def get_login_form(self, request, data=None):
        """Return a styled login form, optionally bound to submitted data."""
        form = AuthenticationForm(request=request, data=data)
        self.__style_form(form)
        return form

    def get_signup_form(self, data=None):
        """Return a styled account creation form."""
        form = SignupForm(data=data)
        self.__style_form(form)
        return form

    @transaction.atomic
    def register(self, data):
        """Validate signup data and create an account when it is valid."""
        form = self.get_signup_form(data)
        if form.is_valid():
            user = form.save()
            UserProfile.objects.create(user=user, role=form.cleaned_data["role"])
            UserSettingsService().for_user(user)
        return form

    def authenticate(self, request, data):
        """Validate credentials and start a session for valid credentials."""
        form = self.get_login_form(request, data)
        if form.is_valid():
            auth_login(request, form.get_user())
        return form

    def logout(self, request):
        """End the current authenticated session."""
        auth_logout(request)

    def get_profile(self, user):
        """Return the user's profile, creating the default profile if needed."""
        profile, _ = UserProfile.objects.get_or_create(user=user)
        return profile

    def get_landing_route(self, user):
        """Return the first page available to the user's selected role."""
        profile = self.get_profile(user)
        if profile.role == UserProfile.USER:
            return "chatbot:page"
        return "dashboard"

    def __style_form(self, form):
        for field in form.fields.values():
            if field.widget.input_type != "radio":
                field.widget.attrs["class"] = "form-control"