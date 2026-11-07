from django import forms
from django.contrib.auth.forms import UserCreationForm

from accounts.models import UserProfile


class SignupForm(UserCreationForm):
    """Collect credentials and a required profile role during signup."""

    role = forms.ChoiceField(
        choices=UserProfile.ROLE_CHOICES,
        required=True,
        widget=forms.RadioSelect(attrs={"class": "role-radio"}),
    )