# Manages chat conversations, saves each reply, and records how long it took.
import logging
import threading

from django.contrib.auth import get_user_model
from django.db import close_old_connections, transaction
from django.utils import timezone

from chatbot.errors import ChatNotFoundError, ChatValidationError
from chatbot.interfaces.document_retriever_interface import DocumentRetrieverInterface
from chatbot.models import Chat, ChatMessage, QueryDiagnostic
from chatbot.services.chat_memory import ChatMemory
from chatbot.services.chat_prompt_builder import ChatPromptBuilder
from chatbot.services.citation_extractor import CitationExtractor
from chatbot.services.query_diagnostics import QueryDiagnostics
from chatbot.services.question_classifier import QuestionClassifier
from chatbot.services.reply_generator import ReplyGenerator
from chatbot.services.reply_timer import ReplyTimer
from proj3.interfaces.ai_model_interface import AIModelError, AIModelInterface
from proj3.services.claude_ai_model import ClaudeAIModel
from todo.services.todo_extractor import TodoExtractor
from todo.services.todo_service import TodoService

logger = logging.getLogger(__name__)


class ChatService:
    """Coordinate conversation ownership, saved history, and assistant replies."""

    MAX_MESSAGE_LENGTH = 4000
    # Even, so the trimmed history always starts with a user turn.
    __MAX_HISTORY_MESSAGES = 20

    def __init__(
        self,
        ai_model: AIModelInterface | None = None,
        retriever: DocumentRetrieverInterface | None = None,
        prompt_builder: ChatPromptBuilder | None = None,
        todo_service: TodoService | None = None,
        classifier: QuestionClassifier | None = None,
    ):
        self.__ai_model = ai_model or ClaudeAIModel()
        self.__reply_generator = ReplyGenerator(
            self.__ai_model, retriever, prompt_builder, classifier
        )
        self.__todo_service = todo_service or TodoService(TodoExtractor(self.__ai_model))

    def send_message(self, message, conversation_id=None, user=None, session_key=""):
        """Save a user turn and return the assistant's saved, cited reply."""
        clean_message = self.__validate_message(message)
        chat = self.__get_chat(conversation_id, user, session_key)
        started_at = timezone.now()
        generated = self.__generate_or_record_failure(chat, clean_message, user, started_at)
        reply = self.__assistant_message(generated)
        self.__save_exchange(chat, clean_message, reply, generated.cited_sources)
        self.__record(
            started_at, generated.timer, reply.response_time_ms, self.__outcome(generated)
        )
        self.__schedule_turn_processing(
            user, clean_message, CitationExtractor.strip_markers(reply.content)
        )
        return reply

    @classmethod
    def __validate_message(cls, message):
        if not isinstance(message, str) or not message.strip():
            raise ChatValidationError("Message must not be empty.")
        clean_message = message.strip()
        if len(clean_message) > cls.MAX_MESSAGE_LENGTH:
            raise ChatValidationError(
                f"Message exceeds the {cls.MAX_MESSAGE_LENGTH} character limit."
            )
        return clean_message

    def list_conversations(self, user):
        """Return the signed-in user's conversations with display titles."""
        chats = Chat.objects.filter(user=user).prefetch_related("messages")
        chats = chats.order_by("-updated_at", "-id")
        return [
            {"id": chat.pk, "title": self.__conversation_title(chat)}
            for chat in chats
        ]

    def get_conversation_history(self, user, conversation_id):
        """Return history, with sources, only when the conversation belongs to the user."""
        chat = self.__get_chat(conversation_id, user, "")
        return chat.get_display_history()

    def delete_conversation(self, user, conversation_id):
        """Delete a conversation and its messages only when it belongs to the user."""
        self.__get_chat(conversation_id, user, "").delete()

    @staticmethod
    def __conversation_title(chat):
        for message in chat.messages.all():
            if message.role == ChatMessage.Role.USER:
                title = " ".join(message.content.split())
                return title[:60] or "New chat"
        return "New chat"

    def __get_chat(self, conversation_id, user, session_key):
        owner = self.__owner_fields(user, session_key)
        if conversation_id is None:
            return Chat(**owner)
        try:
            return Chat.objects.get(pk=conversation_id, **owner)
        except Chat.DoesNotExist as error:
            raise ChatNotFoundError from error

    @staticmethod
    def __owner_fields(user, session_key):
        if getattr(user, "is_authenticated", False):
            return {"user": user}
        if not session_key:
            raise ChatValidationError("A browser session is required to start a chat.")
        return {"user": None, "session_key": session_key}

    def __generate_or_record_failure(self, chat, message, user, started_at):
        timer = ReplyTimer()
        history = chat.get_history(limit=self.__MAX_HISTORY_MESSAGES) if chat.pk else []
        try:
            return self.__reply_generator.generate(message, history, user, timer)
        except AIModelError:
            self.__record(started_at, timer, None, QueryDiagnostic.Outcome.MODEL_FAILED)
            raise

    @staticmethod
    def __assistant_message(generated):
        return ChatMessage(
            role=ChatMessage.Role.ASSISTANT,
            content=generated.content,
            response_time_ms=generated.timer.total_ms,
            sources_unavailable=not generated.source_set.available,
            question_type=generated.question_type,
        )

    @staticmethod
    def __outcome(generated):
        if generated.source_set.available:
            return QueryDiagnostic.Outcome.SUCCEEDED
        return QueryDiagnostic.Outcome.RETRIEVAL_UNAVAILABLE

    @staticmethod
    def __record(started_at, timer, total_ms, outcome):
        QueryDiagnostics().record(
            started_at,
            timer.milliseconds(ReplyTimer.RETRIEVAL),
            timer.milliseconds(ReplyTimer.GENERATION),
            total_ms,
            outcome,
        )

    def __schedule_turn_processing(self, user, user_message, assistant_message):
        if not getattr(user, "is_authenticated", False):
            return
        thread = threading.Thread(
            target=self.__process_turn_in_background,
            args=(user.pk, user_message, assistant_message),
            daemon=True,
        )
        thread.start()

    def __process_turn_in_background(self, user_id, user_message, assistant_message):
        close_old_connections()
        try:
            user = get_user_model().objects.get(pk=user_id)
            self.__run_logged(
                "chat memory", user_id, ChatMemory.extract_memory,
                user, user_message, assistant_message,
            )
            self.__run_logged(
                "todo lists", user_id, self.__todo_service.save_from_reply,
                user, assistant_message,
            )
        except Exception:
            logger.exception("Could not process the chat turn for user %s.", user_id)
        finally:
            close_old_connections()

    @staticmethod
    def __run_logged(task_name, user_id, task, *args):
        try:
            task(*args)
        except Exception:
            logger.exception("Could not save %s for user %s.", task_name, user_id)

    @staticmethod
    def __save_exchange(chat, message, reply, cited_sources):
        with transaction.atomic():
            chat.save()
            ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.USER, content=message)
            reply.chat = chat
            reply.save()
            reply.add_citations(cited_sources)
            chat.save(update_fields=["updated_at"])
        return reply
