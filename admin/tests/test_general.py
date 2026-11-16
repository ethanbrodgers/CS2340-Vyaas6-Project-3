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

class UsageLogTests(TestCase):
    def setUp(self):
        from chatbot.models import Chat, ChatMessage

        self.admin = get_user_model().objects.create_user(username="log-admin", password="pw")
        UserProfile.objects.create(user=self.admin, role=UserProfile.ADMINISTRATOR)
        member = get_user_model().objects.create_user(username="alice", password="pw")
        for chat in (Chat.objects.create(user=member), Chat.objects.create(session_key="guest")):
            ChatMessage.objects.create(chat=chat, role="user", content="Help")
            ChatMessage.objects.create(chat=chat, role="assistant", content="Ok", response_time_ms=812)
        self.client.force_login(self.admin)

    def test_log_groups_queries_by_user_and_guest(self):
        response = self.client.get(reverse("admin_tools:log"))

        self.assertContains(response, "<strong>alice</strong> sent 1 query.")
        self.assertContains(response, "<strong>Guest</strong> sent 1 query.")
        self.assertContains(response, "812 ms", count=2)

    def test_log_entries_refresh_requires_administrator(self):
        self.assertContains(self.client.get(reverse("admin_tools:log_entries")), "alice")
        developer = get_user_model().objects.create_user(username="dev", password="pw")
        UserProfile.objects.create(user=developer, role=UserProfile.DEVELOPER)
        self.client.force_login(developer)

        self.assertEqual(self.client.get(reverse("admin_tools:log_entries")).status_code, 403)

    def test_dashboard_shows_tab_cards_for_role(self):
        response = self.client.get(reverse("dashboard"))

        self.assertContains(response, "dashboard-tab-card", count=5)
        self.assertContains(response, "bi-speedometer2")
