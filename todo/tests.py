import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile
from todo.models import TodoItem


class TodoAccessTests(TestCase):
    def test_user_role_can_open_empty_page_with_todo_tab(self):
        user = get_user_model().objects.create_user(
            username="todo-user", password="RelocationHelp2026!"
        )
        UserProfile.objects.create(user=user, role=UserProfile.USER)
        self.client.force_login(user)

        response = self.client.get(reverse("todo:page"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "todo/todo.html")
        self.assertContains(response, "<h1>Todo</h1>")
        self.assertContains(response, ">Chat</a>")
        self.assertContains(response, ">Todo</a>")
        self.assertNotContains(response, "Todo items")

    def test_administrator_cannot_open_todo_page(self):
        user = get_user_model().objects.create_user(
            username="todo-admin", password="RelocationHelp2026!"
        )
        UserProfile.objects.create(user=user, role=UserProfile.ADMINISTRATOR)
        self.client.force_login(user)

        response = self.client.get(reverse("todo:page"))

        self.assertEqual(response.status_code, 403)
        dashboard = self.client.get(reverse("dashboard"))
        self.assertNotContains(dashboard, ">Todo</a>")

    def test_developer_cannot_open_todo_page(self):
        user = get_user_model().objects.create_user(
            username="todo-developer", password="RelocationHelp2026!"
        )
        UserProfile.objects.create(user=user, role=UserProfile.DEVELOPER)
        self.client.force_login(user)

        response = self.client.get(reverse("todo:page"))

        self.assertEqual(response.status_code, 403)
        dashboard = self.client.get(reverse("dashboard"))
        self.assertNotContains(dashboard, ">Todo</a>")

    def test_signed_out_users_are_redirected_to_login(self):
        response = self.client.get(reverse("todo:page"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('todo:page')}",
        )


class TodoItemTests(TestCase):
    def test_item_fields_and_children_relation(self):
        parent = TodoItem.objects.create(label="Parent")
        child = TodoItem.objects.create(label="Child")

        parent.children.add(child)

        parent.refresh_from_db()
        self.assertIsInstance(parent.id, uuid.UUID)
        self.assertEqual(parent.label, "Parent")
        self.assertFalse(parent.complete)
        self.assertEqual(list(parent.children.all()), [child])