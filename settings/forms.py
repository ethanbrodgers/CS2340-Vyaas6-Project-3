from django import forms

from settings.models import UserSettings


class UserSettingsForm(forms.ModelForm):
    """Edit the four preferences on the settings page."""

    class Meta:
        model = UserSettings
        fields = ["display_name", "chat_memory", "text_size", "response_length"]
        help_texts = {
            "display_name": (
                "The name the assistant uses for you. This is only for the AI "
                "and is not shown to other people."
            ),
            "chat_memory": (
                "Saves facts from your chats and uses them in later answers. "
                "While this is off, new facts are not saved and saved facts are not used."
            ),
            "text_size": "Changes text size on Chat, Todo, and Settings.",
            "response_length": "How long the assistant's answers should be.",
        }
        widgets = {
            "display_name": forms.TextInput(attrs={"class": "form-control"}),
            "text_size": forms.Select(attrs={"class": "form-control"}),
            "response_length": forms.Select(attrs={"class": "form-control"}),
        }
        error_messages = {
            "display_name": {"required": "Enter a display name."},
        }

    def clean_display_name(self):
        """Reject a display name that contains a line break."""
        name = self.cleaned_data["display_name"]
        if "\n" in name or "\r" in name:
            raise forms.ValidationError("Enter a display name without a line break.")
        return name
