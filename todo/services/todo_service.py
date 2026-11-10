# Coordinates saving, listing, completing, and deleting a user's todo lists.
from django.db import transaction

from proj3.services.role_access_service import RoleAccessService
from todo.errors import TodoNotFoundError
from todo.models import TodoItem, TodoList


class TodoService:
    """Controller for todo list workflows, scoped to the requesting user."""

    def __init__(self, extractor=None):
        self.__extractor = extractor

    def save_from_reply(self, user, reply_text):
        """Save a todo list for each list of user actions in the reply and return them."""
        if RoleAccessService().has_any_role(user, RoleAccessService.DEVELOPER_ROLES):
            return []
        if self.__extractor is None:
            raise ValueError("TodoService needs an extractor to save lists from replies.")
        lists = self.__extractor.extract(reply_text)
        with transaction.atomic():
            return [self.__create_list(user, data) for data in lists]

    @staticmethod
    def lists_for(user):
        """Return the user's todo lists, newest first, with their items loaded."""
        return TodoList.objects.filter(user=user).prefetch_related("items")

    def toggle_item(self, user, item_id):
        """Flip a task's done state and return the task."""
        item = self.__get(TodoItem, pk=item_id, todo_list__user=user)
        item.toggle()
        return item

    def delete_list(self, user, list_id):
        """Delete one of the user's todo lists and its tasks."""
        self.__get(TodoList, pk=list_id, user=user).delete()

    @staticmethod
    def __create_list(user, data):
        todo_list = TodoList.objects.create(user=user, title=data["title"])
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
