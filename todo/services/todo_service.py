# Coordinates saving, listing, completing, and deleting a user's todo lists.
from dataclasses import dataclass

from django.db import transaction

from chatbot.models import Chat
from proj3.services.role_access_service import RoleAccessService
from todo.errors import TodoNotFoundError
from todo.models import TodoItem, TodoList, TodoReplyCheck


@dataclass(frozen=True)
class TodoReplyOutcome:
    """The lists one reply added and the tasks it marked done."""

    lists: list
    completed_items: list


class TodoService:
    """Controller for todo list workflows, scoped to the requesting user."""

    # Caps how many open tasks are sent to the model with each turn.
    MAX_OPEN_TASKS = 50

    def __init__(self, analyzer=None):
        self.__analyzer = analyzer

    @staticmethod
    def uses_todos(user):
        """Return whether the account keeps todo lists, which only User-role accounts do."""
        if not getattr(user, "is_authenticated", False):
            return False
        return not RoleAccessService().has_any_role(user, RoleAccessService.DEVELOPER_ROLES)

    def add_pending(self, user, reply):
        """Record that the reply's todo work has started, for accounts that keep todo lists."""
        if self.uses_todos(user):
            TodoReplyCheck.objects.create(message=reply)

    def process_reply(self, user, reply_id, user_message, reply_text):
        """Save the reply's new lists, mark tasks it shows are done, and finish its check."""
        check = TodoReplyCheck.objects.select_related("message").filter(
            message_id=reply_id, status=TodoReplyCheck.Status.PENDING
        ).first()
        if check is None:
            return TodoReplyOutcome([], [])
        try:
            outcome = self.__apply(user, check.message, user_message, reply_text)
        except Exception:
            check.finish(TodoReplyCheck.Status.FAILED)
            raise
        check.finish(TodoReplyCheck.Status.DONE)
        return outcome

    @staticmethod
    def lists_for(user):
        """Return the user's todo lists, newest first, with their items loaded."""
        return TodoList.objects.filter(user=user).prefetch_related("items")

    def lists_for_chat(self, user, conversation_id):
        """Return the todo lists made from one of the user's conversations."""
        return self.lists_for(user).filter(message__chat=self.owned_chat(user, conversation_id))

    @staticmethod
    def owned_chat(user, conversation_id):
        """Return the user's conversation, or raise TodoNotFoundError."""
        try:
            return Chat.get_owned(conversation_id, user)
        except Chat.DoesNotExist as error:
            raise TodoNotFoundError("That chat was not found.") from error

    def toggle_item(self, user, item_id):
        """Flip a task's done state and return the task."""
        item = self.__get(TodoItem, pk=item_id, todo_list__user=user)
        item.toggle()
        return item

    def delete_list(self, user, list_id):
        """Delete one of the user's todo lists and its tasks."""
        self.__get(TodoList, pk=list_id, user=user).delete()

    def __apply(self, user, reply, user_message, reply_text):
        if self.__analyzer is None:
            raise ValueError("TodoService needs an analyzer to process replies.")
        open_items = self.__open_items(user)
        analysis = self.__analyzer.analyze(
            user_message, reply_text, [item.name for item in open_items]
        )
        finished = [open_items[index] for index in analysis.completed]
        with transaction.atomic():
            lists = [self.__create_list(user, reply, data) for data in analysis.lists]
            for item in finished:
                item.mark_done(reply)
        return TodoReplyOutcome(lists, finished)

    def __open_items(self, user):
        return list(
            TodoItem.objects.filter(todo_list__user=user, complete=False)
            .order_by("-todo_list__created_at", "position")[: self.MAX_OPEN_TASKS]
        )

    @staticmethod
    def __create_list(user, reply, data):
        todo_list = TodoList.objects.create(user=user, title=data["title"], message=reply)
        TodoItem.objects.bulk_create(
            TodoItem(todo_list=todo_list, position=index, **item)
            for index, item in enumerate(data["items"])
        )
        return todo_list

    @staticmethod
    def __get(model, **lookup):
        try:
            return model.objects.get(**lookup)
        except model.DoesNotExist as error:
            raise TodoNotFoundError(f"That {model._meta.verbose_name} was not found.") from error
