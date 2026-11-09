# Manages chat conversations, validates input, and stores assistant responses.
import logging
import threading
import time

from django.contrib.auth import get_user_model
from django.db import close_old_connections, transaction

from chatbot.errors import ChatNotFoundError, ChatValidationError
from chatbot.models import Chat, ChatMessage
from chatbot.services.chat_memory import ChatMemory
from proj3.interfaces.ai_model_interface import AIModelError, AIModelInterface
from proj3.services.claude_ai_model import ClaudeAIModel

logger = logging.getLogger(__name__)


class ChatService:
    """Coordinate conversation history and assistant responses."""

    __MAX_MESSAGE_LENGTH = 4000
    # Even, so the trimmed history always starts with a user turn.
    __MAX_HISTORY_MESSAGES = 20
    __SYSTEM_PROMPT = """
    You help people think through relocation after natural disasters.
    Give clear, practical, empathetic answers. Do not claim to know current conditions or official instructions unless they are provided. For immediate danger, direct the user to local emergency services.
    """

    def __init__(self, ai_model: AIModelInterface | None = None):
        self.__ai_model = ai_model or ClaudeAIModel()

    def send_message(self, message, conversation_id=None, user=None, session_key=""):
        """Save a user turn and return the assistant's saved reply."""
        clean_message = self.__validate_message(message)
        chat = self.__get_chat(conversation_id, user, session_key)
        messages = self.__messages_for_model(chat, clean_message)
        started = time.perf_counter()
        response = self.__ai_model.generate_response(self.__SYSTEM_PROMPT, messages)
        response_time = round((time.perf_counter() - started) * 1000)
        reply = self.__save_exchange(chat, clean_message, response, response_time)
        self.__schedule_memory_extraction(user, clean_message, reply.content)
        return reply

    def list_conversations(self, user):
        """Return the signed-in user's conversations with display titles."""
        chats = Chat.objects.filter(user=user).prefetch_related("messages")
        chats = chats.order_by("-updated_at", "-id")
        return [
            {"id": chat.pk, "title": self.__conversation_title(chat)}
            for chat in chats
        ]

    def get_conversation_history(self, user, conversation_id):
        """Return history only when the conversation belongs to the user."""
        chat = self.__get_chat(conversation_id, user, "")
        return chat.get_history()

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

    def __schedule_memory_extraction(self, user, user_message, assistant_message):
        if not getattr(user, "is_authenticated", False):
            return
        thread = threading.Thread(
            target=self.__extract_memory_in_background,
            args=(user.pk, user_message, assistant_message),
            daemon=True,
        )
        thread.start()

    def __extract_memory_in_background(self, user_id, user_message, assistant_message):
        close_old_connections()
        try:
            user = get_user_model().objects.get(pk=user_id)
            ChatMemory.extract_memory(user, user_message, assistant_message)
        except Exception:
            logger.exception("Could not save chat memory for user %s.", user_id)
        finally:
            close_old_connections()

    def __messages_for_model(self, chat, message):
        history = chat.get_history(limit=self.__MAX_HISTORY_MESSAGES) if chat.pk else []
        return history + [{"role": ChatMessage.Role.USER, "content": message}]

    @staticmethod
    def __save_exchange(chat, message, response, response_time):
        if not isinstance(response, str) or not response.strip():
            raise AIModelError("The language model returned an empty response.")
        with transaction.atomic():
            chat.save()
            ChatMessage.objects.create(
                chat=chat,
                role=ChatMessage.Role.USER,
                content=message,
            )
            assistant_message = ChatMessage.objects.create(
                chat=chat,
                role=ChatMessage.Role.ASSISTANT,
                content=response.strip(),
                response_time_ms=response_time,
            )
            chat.save(update_fields=["updated_at"])
        return assistant_message
