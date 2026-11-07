from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile


class AuthenticationFlowTests(TestCase):
    def test_root_shows_login_form_and_signup_link(self):
        response = self.client.get(reverse("login"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "auth.html")
        self.assertContains(response, "Log in")
        self.assertContains(response, reverse("signup"))

    def test_signup_creates_account_and_returns_to_login(self):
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
        self.assertTrue(get_user_model().objects.filter(username="newuser").exists())
        self.assertEqual(UserProfile.objects.get(user__username="newuser").role, UserProfile.USER)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_invalid_signup_keeps_form_and_errors_visible(self):
        response = self.client.post(
            reverse("signup"),
            {
                "username": "newuser",
                "password1": "RelocationHelp2026!",
                "password2": "DifferentPassword2026!",
                "role": UserProfile.USER,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "signup.html")
        self.assertFalse(get_user_model().objects.filter(username="newuser").exists())
        self.assertContains(response, "The two password fields didn")

    def test_signup_saves_each_supported_role(self):
        for role in (UserProfile.USER, UserProfile.ADMINISTRATOR, UserProfile.DEVELOPER):
            with self.subTest(role=role):
                username = f"{role}_account"
                response = self.client.post(
                    reverse("signup"),
                    {
                        "username": username,
                        "password1": "RelocationHelp2026!",
                        "password2": "RelocationHelp2026!",
                        "role": role,
                    },
                )

                self.assertRedirects(response, reverse("login"))
                self.assertEqual(UserProfile.objects.get(user__username=username).role, role)

    def test_signup_rejects_unknown_role(self):
        response = self.client.post(
            reverse("signup"),
            {
                "username": "invalidrole",
                "password1": "RelocationHelp2026!",
                "password2": "RelocationHelp2026!",
                "role": "superuser",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username="invalidrole").exists())

    def test_valid_login_opens_dashboard(self):
        user = get_user_model().objects.create_user(
            username="existinguser", password="RelocationHelp2026!"
        )
        UserProfile.objects.create(user=user, role=UserProfile.ADMINISTRATOR)

        response = self.client.post(
            reverse("login"),
            {"username": user.username, "password": "RelocationHelp2026!"},
        )

        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_user_login_opens_chat_without_dashboard(self):
        user = get_user_model().objects.create_user(
            username="regularuser", password="RelocationHelp2026!"
        )
        UserProfile.objects.create(user=user, role=UserProfile.USER)

        response = self.client.post(
            reverse("login"),
            {"username": user.username, "password": "RelocationHelp2026!"},
        )

        self.assertRedirects(response, reverse("chatbot:page"))
        chat_response = self.client.get(reverse("chatbot:page"))
        self.assertContains(chat_response, ">Chat</a>")
        self.assertNotContains(chat_response, ">Home</a>")

    def test_developer_login_opens_dashboard(self):
        user = get_user_model().objects.create_user(
            username="developer", password="RelocationHelp2026!"
        )
        UserProfile.objects.create(user=user, role=UserProfile.DEVELOPER)

        response = self.client.post(
            reverse("login"),
            {"username": user.username, "password": "RelocationHelp2026!"},
        )

        self.assertRedirects(response, reverse("dashboard"))

    def test_invalid_login_does_not_authenticate(self):
        response = self.client.post(
            reverse("login"),
            {"username": "unknown", "password": "not-the-password"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "auth.html")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_dashboard_has_tabs_and_logout_returns_to_login(self):
        user = get_user_model().objects.create_user(
            username="existinguser", password="RelocationHelp2026!"
        )
        UserProfile.objects.create(user=user, role=UserProfile.ADMINISTRATOR)
        self.client.force_login(user)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard.html")
        self.assertContains(response, reverse("dashboard"))
        self.assertContains(response, reverse("chatbot:page"))

        logout_response = self.client.post(reverse("logout"))

        self.assertRedirects(logout_response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_dashboard_redirects_signed_out_users_to_login(self):
        response = self.client.get(reverse("dashboard"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('dashboard')}",
        )

    def test_user_role_cannot_open_dashboard(self):
        user = get_user_model().objects.create_user(
            username="regularuser", password="RelocationHelp2026!"
        )
        UserProfile.objects.create(user=user, role=UserProfile.USER)
        self.client.force_login(user)

        response = self.client.get(reverse("dashboard"))

        self.assertRedirects(response, reverse("chatbot:page"))

    def test_dashboard_shows_profile_specific_summary(self):
        user = get_user_model().objects.create_user(
            username="administrator", password="RelocationHelp2026!"
        )
        UserProfile.objects.create(user=user, role=UserProfile.ADMINISTRATOR)
        self.client.force_login(user)

        response = self.client.get(reverse("dashboard"))

        self.assertContains(response, "<title>Admin Dashboard</title>")
        self.assertContains(response, "<h1>Admin Dashboard</h1>")
        self.assertContains(response, "Account type: <strong>Administrator</strong>")
        self.assertContains(response, "administrator-oriented project navigation")

    def test_developer_dashboard_has_developer_title(self):
        user = get_user_model().objects.create_user(
            username="developer", password="RelocationHelp2026!"
        )
        UserProfile.objects.create(user=user, role=UserProfile.DEVELOPER)
        self.client.force_login(user)

        response = self.client.get(reverse("dashboard"))

        self.assertContains(response, "<title>Developer Dashboard</title>")
        self.assertContains(response, "<h1>Developer Dashboard</h1>")