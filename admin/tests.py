from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile


class AdminPageAccessTests(TestCase):
    def test_administrator_sees_and_can_open_all_admin_pages(self):
        administrator = self.__create_user("page-admin", UserProfile.ADMINISTRATOR)
        self.client.force_login(administrator)

        dashboard = self.client.get(reverse("dashboard"))
        page_titles = {
            "log": "Usage Log",
            "performance": "Performance",
            "database": "Database",
            "config": "Configuration",
        }
        for page_name, page_title in page_titles.items():
            self.assertContains(dashboard, reverse(f"admin_tools:{page_name}"))
            response = self.client.get(reverse(f"admin_tools:{page_name}"))
            self.assertEqual(response.status_code, 200)
            self.assertTemplateUsed(response, f"admin/{page_name}.html")
            self.assertContains(response, f"<h1>{page_title}</h1>")

    def test_developer_sees_only_database_and_config(self):
        developer = self.__create_user("page-developer", UserProfile.DEVELOPER)
        self.client.force_login(developer)

        dashboard = self.client.get(reverse("dashboard"))

        self.assertContains(dashboard, reverse("admin_tools:database"))
        self.assertContains(dashboard, reverse("admin_tools:config"))
        self.assertNotContains(dashboard, reverse("admin_tools:log"))
        self.assertNotContains(dashboard, reverse("admin_tools:performance"))
        self.assertEqual(self.client.get(reverse("admin_tools:database")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin_tools:config")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin_tools:log")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin_tools:performance")).status_code, 403)

    def test_user_role_cannot_see_or_open_admin_pages(self):
        user = self.__create_user("page-user", UserProfile.USER)
        self.client.force_login(user)

        dashboard = self.client.get(reverse("chatbot:page"))

        for page_name in ("log", "performance", "database", "config"):
            self.assertNotContains(dashboard, reverse(f"admin_tools:{page_name}"))
            self.assertEqual(self.client.get(reverse(f"admin_tools:{page_name}")).status_code, 403)

    def test_signed_out_visitors_are_redirected_to_login(self):
        response = self.client.get(reverse("admin_tools:database"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('admin_tools:database')}",
        )

    @staticmethod
    def __create_user(username, role):
        user = get_user_model().objects.create_user(
            username=username,
            password="RelocationHelp2026!",
        )
        UserProfile.objects.create(user=user, role=role)
        return user