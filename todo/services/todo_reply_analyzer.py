# Uses a language model to find new todo lists in a reply and tasks the user says are done.
import re

from proj3.interfaces.ai_model_interface import AIModelInterface
from proj3.services.json_response_parser import JsonResponseParser
from todo.errors import TodoExtractionError
from todo.services.todo_analysis import TodoAnalysis
from todo.services.todo_analysis_validator import TodoAnalysisValidator


class TodoReplyAnalyzer:
    """Turn one chat turn into validated new todo lists and finished open tasks."""

    __LIST_LINE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\S", re.MULTILINE)
    __SYSTEM_PROMPT = """
    You read one turn of a chat between a user and a disaster relocation assistant.
    You get the user's message, the assistant's reply, and the user's numbered open tasks.

    First, find every list in the reply whose items are actions the user needs to take.
    Ignore lists that only give facts, options to read about, or things other people do.
    Keep each separate list separate, in the order it appears.
    Give each list a short title and copy each action as a short task name.
    Rate each task's priority by the harm of not completing it soon:
      "high" if delaying it could threaten the user's life or safety,
      "medium" if delaying it could cause serious harm that is not life-threatening, such as losing housing, money, or aid,
      "low" if delaying it is not harmful or threatening.

    Second, list the numbers of the open tasks that the user's message clearly says are already done.
    Count a task as done only when the user says they finished it.
    Plans, questions, partial progress, and the assistant's advice do not count.

    Return a JSON object and nothing else, with no markdown, following the schema:
        {"lists": [{"title": "short title", "items": [{"name": "task", "priority": "high"}]}], "completed": [1, 3]}
    Use an empty lists list when the reply has no list of user actions,
    and an empty completed list when no open task is done.
    """

    def __init__(self, ai_model: AIModelInterface):
        self.__ai_model = ai_model
        self.__parser = JsonResponseParser(TodoExtractionError, "Todo")

    def analyze(self, user_message, reply_text, open_task_names):
        """Return the reply's new todo lists and the indexes of open tasks the user finished."""
        has_list = bool(self.__LIST_LINE.search(reply_text or ""))
        if not has_list and not open_task_names:
            return TodoAnalysis.empty()
        response = self.__ai_model.generate_response(
            self.__SYSTEM_PROMPT,
            [{"role": "user", "content": self.__turn_text(user_message, reply_text, open_task_names)}],
        )
        validator = TodoAnalysisValidator(len(open_task_names))
        analysis = validator.validate(self.__parser.parse(response))
        # Only a reply written as a list can add lists, however the model reads it.
        return analysis if has_list else TodoAnalysis([], analysis.completed)

    @staticmethod
    def __turn_text(user_message, reply_text, open_task_names):
        numbered = "\n".join(
            f"{number}. {name}" for number, name in enumerate(open_task_names, start=1)
        )
        return (
            f"User message:\n{user_message}\n\n"
            f"Assistant reply:\n{reply_text}\n\n"
            f"Open tasks:\n{numbered or 'None'}"
        )
