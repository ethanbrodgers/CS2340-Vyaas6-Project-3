# Manages chat conversations, grounds replies in reference documents, and stores the results.
import logging
import threading
import time
from dataclasses import dataclass

from django.contrib.auth import get_user_model
from django.db import close_old_connections, transaction
from django.utils import timezone

from chatbot.errors import ChatNotFoundError, ChatValidationError
from chatbot.interfaces.document_retriever_interface import (
    DocumentRetrievalError,
    DocumentRetrieverInterface,
)
from chatbot.models import Chat, ChatMessage, QueryDiagnostic
from chatbot.services.chat_memory import ChatMemory
from chatbot.services.chat_prompt_builder import ChatPromptBuilder
from chatbot.services.citation_extractor import CitationExtractor
from chatbot.services.query_diagnostics import QueryDiagnostics
from chatbot.services.source_set import SourceSet
from chatbot.services.vector_db_retriever import VectorDBRetriever
from proj3.interfaces.ai_model_interface import AIModelError, AIModelInterface
from proj3.services.claude_ai_model import ClaudeAIModel
from todo.services.todo_extractor import TodoExtractor
from todo.services.todo_service import TodoService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _ChatAttempt:
    """Timing for a reply that was produced and is ready to save."""

    reply: ChatMessage
    cited_sources: list
    started_at: object
    retrieval_ms: int
    generation_ms: int
    total_ms: int
    outcome: str


class ChatService:
    """Coordinate conversation history, document search, and assistant responses."""

    __MAX_MESSAGE_LENGTH = 4000
    # Even, so the trimmed history always starts with a user turn.
    __MAX_HISTORY_MESSAGES = 20

    def __init__(
        self,
        ai_model: AIModelInterface | None = None,
        retriever: DocumentRetrieverInterface | None = None,
        prompt_builder: ChatPromptBuilder | None = None,
        todo_service: TodoService | None = None,
    ):
        self.__ai_model = ai_model or ClaudeAIModel()
        self.__retriever = retriever or VectorDBRetriever()
        self.__prompt_builder = prompt_builder or ChatPromptBuilder()
        self.__todo_service = todo_service or TodoService(TodoExtractor(self.__ai_model))

    def send_message(self, message, conversation_id=None, user=None, session_key=""):
        """Save a user turn and return the assistant's saved, cited reply."""
        clean_message = self.__validate_message(message)
        chat = self.__get_chat(conversation_id, user, session_key)
        attempt = self.__answer(chat, clean_message, user)
        self.__save_exchange(chat, clean_message, attempt.reply, attempt.cited_sources)
        self.__record_attempt(attempt)
        self.__schedule_turn_processing(
            user,
            clean_message,
            CitationExtractor.strip_markers(attempt.reply.content),
        )
        return attempt.reply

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

    def __validate_message(self, message):
        if not isinstance(message, str) or not message.strip():
            raise ChatValidationError("Message must not be empty.")
        clean_message = message.strip()
        if len(clean_message) > self.__MAX_MESSAGE_LENGTH:
            raise ChatValidationError(
                f"Message exceeds the {self.__MAX_MESSAGE_LENGTH} character limit."
            )
        return clean_message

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

    @staticmethod
    def __search_text(chat, message):
        # Follow-ups like "What if they deny me?" need the previous question to find anything.
        # The new message goes first so it survives if the embedder cuts off long text.
        previous = chat.get_latest_user_message()
        return f"{message}\n{previous}" if previous else message

    def __answer(self, chat, message, user):
        started_at = timezone.now()
        started = time.perf_counter()
        source_set, retrieval_ms = self.__timed_sources(chat, message, user)
        content, cited_sources, generation_ms = self.__reply_or_record_failure(
            chat, message, source_set, started_at, retrieval_ms
        )
        total_ms = self.__milliseconds_since(started)
        return _ChatAttempt(
            reply=self.__assistant_message(content, total_ms, source_set),
            cited_sources=cited_sources,
            started_at=started_at,
            retrieval_ms=retrieval_ms,
            generation_ms=generation_ms,
            total_ms=total_ms,
            outcome=self.__outcome(source_set),
        )

    def __timed_sources(self, chat, message, user):
        started = time.perf_counter()
        source_set = self.__find_sources(self.__search_text(chat, message), user)
        return source_set, self.__milliseconds_since(started)

    def __reply_or_record_failure(
        self, chat, message, source_set, started_at, retrieval_ms
    ):
        started = time.perf_counter()
        try:
            content, cited_sources = self.__generate_reply(chat, message, source_set)
        except AIModelError:
            self.__record(
                started_at,
                retrieval_ms,
                self.__milliseconds_since(started),
                None,
                QueryDiagnostic.Outcome.MODEL_FAILED,
            )
            raise
        return content, cited_sources, self.__milliseconds_since(started)

    @staticmethod
    def __assistant_message(content, total_ms, source_set):
        return ChatMessage(
            role=ChatMessage.Role.ASSISTANT,
            content=content,
            response_time_ms=total_ms,
            sources_unavailable=not source_set.available,
        )

    @staticmethod
    def __outcome(source_set):
        if source_set.available:
            return QueryDiagnostic.Outcome.SUCCEEDED
        return QueryDiagnostic.Outcome.RETRIEVAL_UNAVAILABLE

    @staticmethod
    def __record(started_at, retrieval_ms, generation_ms, total_ms, outcome):
        QueryDiagnostics().record(
            started_at, retrieval_ms, generation_ms, total_ms, outcome
        )

    def __record_attempt(self, attempt):
        self.__record(
            attempt.started_at,
            attempt.retrieval_ms,
            attempt.generation_ms,
            attempt.total_ms,
            attempt.outcome,
        )

    @staticmethod
    def __milliseconds_since(started):
        return round((time.perf_counter() - started) * 1000)

    def __find_sources(self, search_text, user):
        try:
            return SourceSet(self.__retriever.retrieve(search_text, user))
        except DocumentRetrievalError:
            logger.warning("Answering without reference documents because search failed.")
            return SourceSet.unavailable()

    def __generate_reply(self, chat, message, source_set):
        system_prompt = self.__prompt_builder.build(source_set)
        messages = self.__messages_for_model(chat, message)
        response = self.__ai_model.generate_response(system_prompt, messages)
        if not isinstance(response, str):
            raise AIModelError("The language model returned an unexpected response.")
        content, cited_sources = CitationExtractor(source_set).extract(response)
        if not content:
            raise AIModelError("The language model returned an empty response.")
        return content, cited_sources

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

    def __messages_for_model(self, chat, message):
        history = chat.get_history(limit=self.__MAX_HISTORY_MESSAGES) if chat.pk else []
        history = [self.__without_old_citations(turn) for turn in history]
        return history + [{"role": ChatMessage.Role.USER, "content": message}]

    @staticmethod
    def __without_old_citations(turn):
        # Old [n] markers refer to earlier sources and would clash with this message's numbering.
        if turn["role"] != ChatMessage.Role.ASSISTANT:
            return turn
        return {"role": turn["role"], "content": CitationExtractor.strip_markers(turn["content"])}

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
