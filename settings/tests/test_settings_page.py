from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile
from settings.models import UserSettings


class SettingsPageTests(TestCase):
    def test_signed_out_visitors_are_sent_to_login(self):
        response = self.client.get(reverse("settings:page"))

        self.assertRedirects(response, f"{reverse('login')}?next={reverse('settings:page')}")

    def test_every_role_can_open_and_save_settings(self):
        for role in (UserProfile.USER, UserProfile.ADMINISTRATOR, UserProfile.DEVELOPER):
            with self.subTest(role=role):
                user = self.__user(role, role)
                self.client.force_login(user)

                page = self.client.get(reverse("settings:page"))
                saved = self.client.post(reverse("settings:page"), self.__payload("River"), follow=True)

                self.assertEqual(page.status_code, 200)
                self.assertContains(page, "The name the assistant uses for you.")
                self.assertContains(saved, "Settings saved.")
                self.assertEqual(UserSettings.objects.get(user=user).display_name, "River")

    def test_page_lists_each_setting_with_its_description(self):
        self.client.force_login(self.__user("ada", UserProfile.USER))

        response = self.client.get(reverse("settings:page"))
        form = response.context["form"]

        self.assertContains(response, "This is only for the AI and is not shown to other people.")
        self.assertContains(response, "While this is off, new facts are not saved")
        self.assertContains(response, "Changes text size on Chat, Todo, and Settings.")
        self.assertContains(response, "How long the assistant")
        self.assertContains(response, "answers should be.")
        self.assertContains(response, "small text-muted")
        self.assertNotContains(response, "sentences")
        self.assertEqual(form["display_name"].value(), "ada")
        self.assertTrue(form["chat_memory"].value())
        self.assertEqual(form["text_size"].value(), UserSettings.MEDIUM)
        self.assertEqual(form["response_length"].value(), UserSettings.AVERAGE)
        self.assertContains(response, "To the point")
        self.assertContains(response, "Average")
        self.assertContains(response, "Detailed")

    def test_settings_link_comes_after_role_links_and_before_log_out(self):
        expectations = {
            UserProfile.USER: "todo:page",
            UserProfile.ADMINISTRATOR: "testing:base",
            UserProfile.DEVELOPER: "testing:base",
        }

        for role, earlier in expectations.items():
            with self.subTest(role=role):
                self.client.force_login(self.__user(role, role))
                html = self.client.get(reverse("settings:page")).content.decode()
                settings_at = html.find(reverse("settings:page"))
                self.assertLess(html.find(reverse("chatbot:page")), settings_at)
                self.assertLess(html.find(reverse(earlier)), settings_at)
                self.assertLess(settings_at, html.find("Log out"))

    def test_blank_display_name_keeps_the_previous_name(self):
        user = self.__user("ada", UserProfile.USER)
        self.client.force_login(user)
        self.client.get(reverse("settings:page"))

        response = self.client.post(reverse("settings:page"), self.__payload("   "))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a display name.")
        row = UserSettings.objects.get(user=user)
        self.assertEqual(row.display_name, "ada")
        self.assertEqual(row.text_size, UserSettings.MEDIUM)

    def test_text_size_applies_on_chat_todo_and_settings_only(self):
        user = self.__user("ada", UserProfile.USER)
        self.client.force_login(user)
        self.client.post(reverse("settings:page"), self.__payload("Ada", text_size=UserSettings.LARGE))

        for url_name in ("settings:page", "chatbot:page", "todo:page"):
            page = self.client.get(reverse(url_name))
            self.assertContains(page, 'class="text-size-large"')

        self.client.force_login(self.__user("admin", UserProfile.ADMINISTRATOR))
        self.client.post(
            reverse("settings:page"),
            self.__payload("Admin", text_size=UserSettings.LARGE),
        )
        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, '<html lang="en" class="">')
        self.assertNotContains(dashboard, "text-size-")

    def test_display_name_is_absent_from_the_chat_page(self):
        user = self.__user("ada", UserProfile.USER)
        self.client.force_login(user)
        self.client.post(reverse("settings:page"), self.__payload("Only For The Assistant"))

        chat = self.client.get(reverse("chatbot:page"))

        self.assertNotContains(chat, "Only For The Assistant")

    def __payload(self, display_name, text_size=UserSettings.MEDIUM):
        return {
            "display_name": display_name,
            "chat_memory": "on",
            "text_size": text_size,
            "response_length": UserSettings.AVERAGE,
        }

    @staticmethod
    def __user(username, role):
        user = get_user_model().objects.create_user(username=username, password="password")
        UserProfile.objects.create(user=user, role=role)
        return user
