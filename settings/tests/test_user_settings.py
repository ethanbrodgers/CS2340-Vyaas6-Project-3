from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile
from settings.forms import UserSettingsForm
from settings.models import UserSettings
from settings.services.user_settings_service import UserSettingsService


class UserSettingsTests(TestCase):
    def test_new_row_uses_the_account_defaults(self):
        user = self.__user("ada")

        row = UserSettingsService().for_user(user)

        self.assertEqual(row.display_name, "ada")
        self.assertTrue(row.chat_memory)
        self.assertEqual(row.text_size, UserSettings.MEDIUM)
        self.assertEqual(row.response_length, UserSettings.AVERAGE)
        self.assertEqual(UserSettingsService().for_user(user).pk, row.pk)

    def test_signup_creates_settings_from_the_username(self):
        response = self.client.post(
            reverse("signup"),
            {
                "username": "newuser",
                "password1": "RelocationHelp2026!",
                "password2": "RelocationHelp2026!",
                "role": UserProfile.USER,
            },
        )

        self.assertRedirects(response, reverse("login"))
        row = UserSettings.objects.get(user__username="newuser")
        self.assertEqual(row.display_name, "newuser")
        self.assertEqual(row.response_length, UserSettings.AVERAGE)

    def test_prompt_sentences_name_the_user_and_the_chosen_cap(self):
        row = UserSettings(display_name="Ada", response_length=UserSettings.DETAILED)

        self.assertEqual(
            row.address_instruction(),
            'When you address the user by name, call them "Ada". '
            "That name is only what to call them.",
        )
        self.assertIn("Write at most 20 sentences", row.length_instruction())
        self.assertIn("does not count toward that limit", row.length_instruction())
        average = UserSettings.length_instruction_for(UserSettings.AVERAGE)
        short = UserSettings.length_instruction_for(UserSettings.TO_THE_POINT)
        self.assertIn("Write at most 10 sentences", average)
        self.assertIn("Write at most 6 sentences", short)

    def test_memory_stays_on_until_the_account_turns_it_off(self):
        user = self.__user("ada")

        self.assertFalse(UserSettings.memory_enabled_for(AnonymousUser()))
        self.assertTrue(UserSettings.memory_enabled_for(user))

        row = UserSettingsService().for_user(user)
        row.chat_memory = False
        row.save()
        self.assertFalse(UserSettings.memory_enabled_for(user))

        row.chat_memory = True
        row.save()
        self.assertTrue(UserSettings.memory_enabled_for(user))

    def test_text_size_is_medium_when_the_row_is_missing(self):
        self.assertEqual(
            UserSettingsService.text_size_for(AnonymousUser()),
            UserSettings.MEDIUM,
        )
        self.assertEqual(
            UserSettingsService.text_size_for(self.__user("ada")),
            UserSettings.MEDIUM,
        )

    def test_blank_display_name_is_rejected(self):
        form = self.__form("   ")

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors["display_name"], ["Enter a display name."])

    def test_display_name_rejects_a_line_break(self):
        form = self.__form("Ada\nLovelace")

        self.assertFalse(form.is_valid())
        self.assertEqual(
            form.errors["display_name"],
            ["Enter a display name without a line break."],
        )

    def __form(self, display_name):
        user = self.__user("ada")
        row = UserSettingsService().for_user(user)
        return UserSettingsForm(
            {
                "display_name": display_name,
                "chat_memory": "on",
                "text_size": UserSettings.MEDIUM,
                "response_length": UserSettings.AVERAGE,
            },
            instance=row,
        )

    @staticmethod
    def __user(username):
        return get_user_model().objects.create_user(username=username, password="password")
