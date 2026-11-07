# Manages chat conversations, validates input, and stores assistant responses.
import time

from django.db import transaction

from chatbot.models import Chat, ChatMessage
from proj3.interfaces.ai_model_interface import (
    AIModelConfigurationError,
    AIModelError,
    AIModelInterface,
)
from proj3.services.claude_ai_model import ClaudeAIModel


class ChatNotFoundError(Exception):
    """Raised when a conversation is missing or belongs to another owner."""


class ChatService:
    """Coordinate conversation history and assistant responses."""

    __MAX_MESSAGE_LENGTH = 4000
    __SYSTEM_PROMPT = (
        "You help people think through relocation after natural disasters. "
        "Give clear, practical, empathetic answers. Do not claim to know current "
        "conditions or official instructions unless they are provided. For "
        "immediate danger, direct the user to local emergency services."
    )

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
        return self.__save_exchange(chat, clean_message, response, response_time)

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
            raise ValueError("Message must not be empty.")
        clean_message = message.strip()
        if len(clean_message) > self.__MAX_MESSAGE_LENGTH:
            raise ValueError("Message exceeds the 4000 character limit.")
        return clean_message

    @staticmethod
    def __conversation_title(chat):
        for message in chat.messages.all():
            if message.role == ChatMessage.Role.USER:
                title = " ".join(message.content.split())
                return title[:60] or "New chat"
        return "New chat"

    def __get_chat(self, conversation_id, user, session_key):
        if getattr(user, "is_authenticated", False):
            owner = {"user": user}
        else:
            if not session_key:
                raise ValueError("A browser session is required to start a chat.")
            owner = {"user__isnull": True, "session_key": session_key}
        if conversation_id is None:
            return Chat(user=user if owner.get("user") else None,
                        session_key="" if owner.get("user") else session_key)
        try:
            return Chat.objects.get(pk=conversation_id, **owner)
        except Chat.DoesNotExist as error:
            raise ChatNotFoundError from error

    @staticmethod
    def __messages_for_model(chat, message):
        history = chat.get_history() if chat.pk else []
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