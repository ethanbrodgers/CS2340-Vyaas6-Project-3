import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from chatbot.models import Chat, ChatMessage
from chatbot.tests.support import FakeAIModel
from todo.errors import TodoExtractionError, TodoNotFoundError
from todo.models import TodoItem, TodoList, TodoReplyCheck
from todo.services.todo_analysis import TodoAnalysis
from todo.services.todo_reply_analyzer import TodoReplyAnalyzer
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
    ],
    "completed": [],
}


def make_user(username, role=UserProfile.USER):
    user = get_user_model().objects.create_user(username=username, password="password")
    UserProfile.objects.create(user=user, role=role)
    return user


def make_service(response):
    text = response if isinstance(response, str) else json.dumps(response)
    return TodoService(TodoReplyAnalyzer(FakeAIModel(text)))


class TodoReplyAnalyzerTests(TestCase):
    def test_reply_without_list_and_no_open_tasks_skips_model(self):
        model = FakeAIModel(json.dumps(EXTRACTED))

        analysis = TodoReplyAnalyzer(model).analyze("Hi", "Stay safe.", [])

        self.assertEqual(analysis, TodoAnalysis.empty())
        self.assertEqual(model.calls, [])

    def test_returns_separate_lists_and_drops_empty_ones(self):
        payload = {**EXTRACTED, "lists": EXTRACTED["lists"] + [{"title": "Facts", "items": []}]}

        analysis = TodoReplyAnalyzer(FakeAIModel(json.dumps(payload))).analyze("Hi", LIST_REPLY, [])

        self.assertEqual([item["title"] for item in analysis.lists], ["Evacuate", "Aid"])

    def test_sends_numbered_open_tasks_and_returns_zero_based_indexes(self):
        model = FakeAIModel(json.dumps({"lists": [], "completed": [2, 2]}))

        analysis = TodoReplyAnalyzer(model).analyze("I called FEMA.", "Great.", ["Pack", "Call FEMA"])

        self.assertEqual(analysis.completed, [1])
        self.assertIn("1. Pack\n2. Call FEMA", model.calls[0][1][0]["content"])
        self.assertIn("I called FEMA.", model.calls[0][1][0]["content"])

    def test_lists_are_ignored_when_reply_has_no_list(self):
        payload = {**EXTRACTED, "completed": [1]}

        analysis = TodoReplyAnalyzer(FakeAIModel(json.dumps(payload))).analyze(
            "Done.", "Good work.", ["Pack"]
        )

        self.assertEqual(analysis, TodoAnalysis([], [0]))

    def test_rejects_unknown_priority_bad_numbers_and_bad_json(self):
        bad_priority = {"lists": [{"title": "A", "items": [{"name": "B", "priority": "urgent"}]}]}
        responses = [
            json.dumps({**bad_priority, "completed": []}),
            json.dumps({"lists": [], "completed": [3]}),
            json.dumps({"lists": [], "completed": [True]}),
            json.dumps({"lists": []}),
            "not json",
        ]
        for response in responses:
            with self.subTest(response=response), self.assertRaises(TodoExtractionError):
                TodoReplyAnalyzer(FakeAIModel(response)).analyze("Hi", LIST_REPLY, ["Pack", "Call"])


class TodoServiceTests(TestCase):
    def setUp(self):
        self.user = make_user("owner")
        self.chat = Chat.objects.create(user=self.user)
        self.service = make_service(EXTRACTED)

    def test_saves_each_list_linked_to_the_reply_and_finishes_check(self):
        reply = self.__pending_reply()

        self.service.process_reply(self.user, reply.pk, "Help", LIST_REPLY)

        self.assertEqual(TodoList.objects.filter(user=self.user, message=reply).count(), 2)
        item = TodoItem.objects.get(name="Leave the flooded area")
        self.assertEqual(item.priority, TodoItem.Priority.HIGH)
        self.assertEqual(TodoReplyCheck.objects.get(message=reply).status, TodoReplyCheck.Status.DONE)

    def test_marks_open_tasks_done_from_any_chat(self):
        other_chat = Chat.objects.create(user=self.user)
        old_list = TodoList.objects.create(user=self.user, title="Old", message=self.__reply(other_chat))
        task = TodoItem.objects.create(todo_list=old_list, name="Call FEMA")
        reply = self.__pending_reply()

        make_service({"lists": [], "completed": [1]}).process_reply(
            self.user, reply.pk, "I called FEMA.", "Good."
        )

        task.refresh_from_db()
        self.assertTrue(task.complete)
        self.assertEqual(task.completed_by, reply)

    def test_failed_analysis_marks_check_failed_and_raises(self):
        reply = self.__pending_reply()

        with self.assertRaises(TodoExtractionError):
            make_service("not json").process_reply(self.user, reply.pk, "Help", LIST_REPLY)

        reply.todo_check.refresh_from_db()
        self.assertEqual(reply.todo_check.status, TodoReplyCheck.Status.FAILED)
        self.assertFalse(TodoList.objects.exists())

    def test_administrator_replies_get_no_check_and_save_nothing(self):
        admin = make_user("admin", UserProfile.ADMINISTRATOR)
        reply = self.__reply(Chat.objects.create(user=admin))

        self.service.add_pending(admin, reply)
        outcome = self.service.process_reply(admin, reply.pk, "Help", LIST_REPLY)

        self.assertEqual(outcome.lists, [])
        self.assertFalse(TodoReplyCheck.objects.exists())
        self.assertFalse(TodoList.objects.exists())

    def test_hand_toggle_clears_the_completing_reply(self):
        reply = self.__pending_reply()
        todo_list = TodoList.objects.create(user=self.user, title="Aid", message=reply)
        item = TodoItem.objects.create(todo_list=todo_list, name="Call FEMA")
        item.mark_done(reply)

        item.toggle()

        self.assertFalse(item.complete)
        self.assertIsNone(item.completed_by)

    def test_other_users_cannot_toggle_delete_or_list_chat(self):
        self.service.process_reply(self.user, self.__pending_reply().pk, "Help", LIST_REPLY)
        todo_list = TodoList.objects.first()
        other = make_user("other")

        with self.assertRaises(TodoNotFoundError):
            self.service.toggle_item(other, todo_list.items.first().pk)
        with self.assertRaises(TodoNotFoundError):
            self.service.delete_list(other, todo_list.pk)
        with self.assertRaises(TodoNotFoundError):
            self.service.lists_for_chat(other, self.chat.pk)

    def test_deleting_the_chat_deletes_its_lists(self):
        self.service.process_reply(self.user, self.__pending_reply().pk, "Help", LIST_REPLY)

        self.chat.delete()

        self.assertFalse(TodoList.objects.exists())

    def __pending_reply(self):
        reply = self.__reply(self.chat)
        self.service.add_pending(self.user, reply)
        return reply

    @staticmethod
    def __reply(chat):
        return ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.ASSISTANT, content="Reply")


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


class ChatTodoViewTests(TestCase):
    def setUp(self):
        self.user = make_user("owner")
        self.chat = Chat.objects.create(user=self.user)
        self.reply = ChatMessage.objects.create(
            chat=self.chat, role=ChatMessage.Role.ASSISTANT, content="Reply"
        )
        self.client.force_login(self.user)

    def test_panel_shows_only_this_chats_lists_with_delete_buttons(self):
        TodoList.objects.create(user=self.user, title="From this chat", message=self.reply)
        TodoList.objects.create(user=self.user, title="Saved before chat links")

        response = self.client.get(reverse("todo:chat_lists", args=[self.chat.pk]))

        self.assertContains(response, "From this chat")
        self.assertNotContains(response, "Saved before chat links")
        self.assertContains(response, "todo-panel-delete")
        self.assertNotContains(response, "todo-delete-form")

    def test_panel_for_chat_without_lists_shows_empty_message(self):
        response = self.client.get(reverse("todo:chat_lists", args=[self.chat.pk]))

        self.assertContains(response, "No todo lists from this chat yet.")

    def test_notes_describe_added_lists_and_completed_tasks(self):
        todo_list = TodoList.objects.create(user=self.user, title="Aid", message=self.reply)
        TodoItem.objects.create(todo_list=todo_list, name="Call FEMA")
        later = ChatMessage.objects.create(
            chat=self.chat, role=ChatMessage.Role.ASSISTANT, content="Later"
        )
        TodoItem.objects.create(todo_list=todo_list, name="Pack", position=1).mark_done(later)
        TodoReplyCheck.objects.create(message=later)

        data = self.client.get(reverse("todo:chat_notes", args=[self.chat.pk])).json()

        self.assertTrue(data["pending"])
        self.assertEqual(data["notes"], [
            {"message_id": self.reply.pk, "lines": ['Added "Aid" (2 tasks).']},
            {"message_id": later.pk, "lines": ['Marked "Pack" done.']},
        ])

    def test_interrupted_check_is_not_pending(self):
        check = TodoReplyCheck.objects.create(message=self.reply)
        TodoReplyCheck.objects.filter(pk=check.pk).update(
            created_at=timezone.now() - TodoReplyCheck.PENDING_TIMEOUT
        )

        data = self.client.get(reverse("todo:chat_notes", args=[self.chat.pk])).json()

        self.assertFalse(data["pending"])

    def test_delete_api_removes_the_list(self):
        todo_list = TodoList.objects.create(user=self.user, title="Aid", message=self.reply)

        response = self.client.delete(reverse("todo:list_api", args=[todo_list.pk]))

        self.assertEqual(response.json(), {"id": todo_list.pk, "deleted": True})
        self.assertFalse(TodoList.objects.exists())

    def test_other_users_chat_is_not_found(self):
        self.client.force_login(make_user("other"))

        self.assertEqual(
            self.client.get(reverse("todo:chat_lists", args=[self.chat.pk])).status_code, 404
        )
        self.assertEqual(
            self.client.get(reverse("todo:chat_notes", args=[self.chat.pk])).status_code, 404
        )

    def test_developer_accounts_are_refused(self):
        self.client.force_login(make_user("developer", UserProfile.DEVELOPER))

        self.assertEqual(
            self.client.get(reverse("todo:chat_lists", args=[self.chat.pk])).status_code, 403
        )
        self.assertEqual(
            self.client.get(reverse("todo:chat_notes", args=[self.chat.pk])).status_code, 403
        )
