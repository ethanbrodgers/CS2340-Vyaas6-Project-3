from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile


class TestingPageAccessTests(TestCase):
    def test_administrator_can_open_testing_pages_and_sees_tab(self):
        administrator = self.__create_user("testing-admin", UserProfile.ADMINISTRATOR)
        self.client.force_login(administrator)

        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, reverse("testing:base"))
        self.__assert_all_testing_pages_open()

    def test_developer_can_open_testing_pages_and_sees_tab(self):
        developer = self.__create_user("testing-dev", UserProfile.DEVELOPER)
        self.client.force_login(developer)

        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, reverse("testing:base"))
        self.__assert_all_testing_pages_open()

    def test_user_role_cannot_see_or_open_testing_pages(self):
        user = self.__create_user("testing-user", UserProfile.USER)
        self.client.force_login(user)

        page = self.client.get(reverse("chatbot:page"))

        self.assertNotContains(page, reverse("testing:base"))
        for route_name in ("base", "edit", "run"):
            self.assertEqual(self.client.get(reverse(f"testing:{route_name}")).status_code, 403)

    def test_test_base_buttons_open_edit_and_run_pages(self):
        developer = self.__create_user("testing-links", UserProfile.DEVELOPER)
        self.client.force_login(developer)

        response = self.client.get(reverse("testing:base"))

        self.assertContains(response, "<h1>Test Base</h1>")
        self.assertContains(response, reverse("testing:edit"))
        self.assertContains(response, reverse("testing:run"))

    def test_signed_out_users_are_redirected_to_login(self):
        response = self.client.get(reverse("testing:base"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('testing:base')}",
        )

    def __assert_all_testing_pages_open(self):
        for route_name, template_name, page_title in (
            ("base", "testing/testBase.html", "Test Base"),
            ("edit", "testing/edit.html", "Edit"),
            ("run", "testing/run.html", "Run"),
        ):
            response = self.client.get(reverse(f"testing:{route_name}"))
            self.assertEqual(response.status_code, 200)
            self.assertTemplateUsed(response, template_name)
            self.assertContains(response, f"<h1>{page_title}</h1>")

    @staticmethod
    def __create_user(username, role):
        user = get_user_model().objects.create_user(
            username=username,
            password="RelocationHelp2026!",
        )
        UserProfile.objects.create(user=user, role=role)
        return user