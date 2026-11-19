# Verifies who can open the combined Testing page and what the page provides.
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile
from testing.tests.support import create_user


class TestingPageAccessTests(TestCase):
    def test_administrator_can_open_testing_page_and_sees_tab(self):
        self.client.force_login(create_user("testing-admin", UserProfile.ADMINISTRATOR))

        dashboard = self.client.get(reverse("dashboard"))

        self.assertContains(dashboard, reverse("testing:base"))
        self.__assert_testing_page_opens()

    def test_developer_can_open_testing_page_and_sees_tab(self):
        self.client.force_login(create_user("testing-dev", UserProfile.DEVELOPER))

        dashboard = self.client.get(reverse("dashboard"))

        self.assertContains(dashboard, reverse("testing:base"))
        self.__assert_testing_page_opens()

    def test_user_role_cannot_see_or_open_testing_page(self):
        self.client.force_login(create_user("testing-user", UserProfile.USER))

        page = self.client.get(reverse("chatbot:page"))

        self.assertNotContains(page, reverse("testing:base"))
        self.assertEqual(self.client.get(reverse("testing:base")).status_code, 403)

    def test_page_has_editing_and_running_controls(self):
        self.client.force_login(create_user("testing-controls", UserProfile.DEVELOPER))

        response = self.client.get(reverse("testing:base"))

        for api_url in (
            reverse("testing:tests_api"),
            reverse("testing:test_api", args=[0]),
            reverse("testing:run_api"),
        ):
            self.assertContains(response, api_url)
        for element_id in ("test-add", "run-selected", "run-all", "test-dialog", "confirm-dialog"):
            self.assertContains(response, f'id="{element_id}"')
        self.assertContains(response, "testing/testing.js")

    def test_separate_edit_and_run_pages_are_gone(self):
        self.client.force_login(create_user("testing-old", UserProfile.DEVELOPER))

        for old_path in ("edit/", "run/"):
            response = self.client.get(reverse("testing:base") + old_path)
            self.assertEqual(response.status_code, 404)

    def test_signed_out_users_are_redirected_to_login(self):
        response = self.client.get(reverse("testing:base"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('testing:base')}",
        )

    def __assert_testing_page_opens(self):
        response = self.client.get(reverse("testing:base"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "testing/testing.html")
        self.assertContains(response, "<h1>Testing</h1>")
