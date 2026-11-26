# Builds the todo footnotes shown under assistant replies in a chat.
from django.db.models import Count

from todo.models import TodoItem, TodoList, TodoReplyCheck
from todo.services.todo_service import TodoService


class TodoNoteService:
    """Describe, per assistant reply, the todo lists it added and the tasks it marked done."""

    def notes_for(self, user, conversation_id):
        """Return the chat's footnotes and whether any reply's todo work may still finish."""
        chat = TodoService.owned_chat(user, conversation_id)
        lines = {}
        for todo_list in self.__added_lists(chat):
            lines.setdefault(todo_list.message_id, []).append(self.__added_line(todo_list))
        for item in self.__completed_items(chat):
            lines.setdefault(item.completed_by_id, []).append(f'Marked "{item.name}" done.')
        return {
            "conversation_id": chat.pk,
            "pending": self.__has_pending(chat),
            "notes": [
                {"message_id": message_id, "lines": message_lines}
                for message_id, message_lines in sorted(lines.items())
            ],
        }

    @staticmethod
    def __added_lists(chat):
        return (
            TodoList.objects.filter(message__chat=chat)
            .annotate(task_count=Count("items"))
            .order_by("created_at", "id")
        )

    @staticmethod
    def __added_line(todo_list):
        task_word = "task" if todo_list.task_count == 1 else "tasks"
        return f'Added "{todo_list.title}" ({todo_list.task_count} {task_word}).'

    @staticmethod
    def __completed_items(chat):
        return TodoItem.objects.filter(completed_by__chat=chat, complete=True).order_by(
            "todo_list__created_at", "position"
        )

    @staticmethod
    def __has_pending(chat):
        checks = TodoReplyCheck.objects.filter(
            message__chat=chat, status=TodoReplyCheck.Status.PENDING
        )
        return any(check.is_in_progress() for check in checks)
