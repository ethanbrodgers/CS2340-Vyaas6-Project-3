import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile
from chatbot.tests.support import FakeAIModel
from todo.errors import TodoExtractionError, TodoNotFoundError
from todo.models import TodoItem, TodoList
from todo.services.todo_extractor import TodoExtractor
from todo.services.todo_service import TodoService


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
        self.assertContains(response, "No todo lists yet")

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


LIST_REPLY = "Do these now:\n- Leave the flooded area\n- Call FEMA"
EXTRACTED = {
    "lists": [
        {"title": "Evacuate", "items": [{"name": "Leave the flooded area", "priority": "high"}]},
        {"title": "Aid", "items": [{"name": "Call FEMA", "priority": "medium"}]},
    ]
}


def make_user(username, role=UserProfile.USER):
    user = get_user_model().objects.create_user(username=username, password="password")
    UserProfile.objects.create(user=user, role=role)
    return user


class TodoExtractorTests(TestCase):
    def test_reply_without_list_skips_model(self):
        model = FakeAIModel(json.dumps(EXTRACTED))

        self.assertEqual(TodoExtractor(model).extract("Stay safe."), [])
        self.assertEqual(model.calls, [])

    def test_returns_separate_lists_and_drops_empty_ones(self):
        payload = {"lists": EXTRACTED["lists"] + [{"title": "Facts", "items": []}]}

        lists = TodoExtractor(FakeAIModel(json.dumps(payload))).extract(LIST_REPLY)

        self.assertEqual([item["title"] for item in lists], ["Evacuate", "Aid"])

    def test_rejects_unknown_priority_and_bad_json(self):
        bad_priority = {"lists": [{"title": "A", "items": [{"name": "B", "priority": "urgent"}]}]}
        for response in (json.dumps(bad_priority), "not json"):
            with self.subTest(response=response), self.assertRaises(TodoExtractionError):
                TodoExtractor(FakeAIModel(response)).extract(LIST_REPLY)


class TodoServiceTests(TestCase):
    def setUp(self):
        self.user = make_user("owner")
        self.service = TodoService(TodoExtractor(FakeAIModel(json.dumps(EXTRACTED))))

    def test_saves_each_list_with_items(self):
        self.service.save_from_reply(self.user, LIST_REPLY)

        self.assertEqual(TodoList.objects.filter(user=self.user).count(), 2)
        item = TodoItem.objects.get(name="Leave the flooded area")
        self.assertEqual(item.priority, TodoItem.Priority.HIGH)

    def test_administrator_replies_are_not_saved(self):
        admin = make_user("admin", UserProfile.ADMINISTRATOR)

        self.assertEqual(self.service.save_from_reply(admin, LIST_REPLY), [])
        self.assertFalse(TodoList.objects.exists())

    def test_other_users_cannot_toggle_or_delete(self):
        todo_list = self.service.save_from_reply(self.user, LIST_REPLY)[0]
        other = make_user("other")

        with self.assertRaises(TodoNotFoundError):
            self.service.toggle_item(other, todo_list.items.first().pk)
        with self.assertRaises(TodoNotFoundError):
            self.service.delete_list(other, todo_list.pk)


class TodoListProgressTests(TestCase):
    def setUp(self):
        self.todo_list = TodoList.objects.create(user=make_user("owner"), title="Evacuate")

    def test_empty_list_has_no_progress(self):
        self.assertEqual(self.todo_list.completed_count(), 0)
        self.assertEqual(self.todo_list.progress_percent(), 0)

    def test_counts_done_tasks_and_rounds_percent(self):
        for index, complete in enumerate([True, False, False]):
            TodoItem.objects.create(
                todo_list=self.todo_list, name=f"Task {index}", complete=complete
            )

        self.assertEqual(self.todo_list.completed_count(), 1)
        self.assertEqual(self.todo_list.progress_percent(), 33)


class TodoPageTests(TestCase):
    def setUp(self):
        self.user = make_user("owner")
        self.todo_list = TodoList.objects.create(user=self.user, title="Evacuate")
        self.item = TodoItem.objects.create(
            todo_list=self.todo_list, name="Leave the flooded area", priority="high"
        )
        self.client.force_login(self.user)

    def test_page_lists_tasks_with_priority(self):
        response = self.client.get(reverse("todo:page"))

        self.assertContains(response, "Leave the flooded area")
        self.assertContains(response, "High")
        self.assertContains(response, "bi-trash")
        self.assertContains(response, '<span class="todo-done-count">0</span>')

    def test_toggle_strikes_and_unstrikes_task(self):
        url = reverse("todo:toggle_item", args=[self.item.pk])

        self.assertEqual(self.client.post(url).json(), {"complete": True})
        self.assertContains(self.client.get(reverse("todo:page")), "todo-item-complete")
        self.assertEqual(self.client.post(url).json(), {"complete": False})

    def test_delete_removes_only_that_list(self):
        other_list = TodoList.objects.create(user=self.user, title="Aid")

        response = self.client.post(reverse("todo:delete_list", args=[self.todo_list.pk]))

        self.assertRedirects(response, reverse("todo:page"))
        self.assertEqual(list(TodoList.objects.all()), [other_list])
