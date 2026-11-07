# Verifies chat service behavior and conversation persistence.
from django.contrib.auth import get_user_model
from django.test import TestCase

from chatbot.models import Chat, ChatMessage
from chatbot.errors import ChatNotFoundError, ChatValidationError
from chatbot.services.chat_service import ChatService
from proj3.interfaces.ai_model_interface import AIModelError, AIModelInterface


class FakeAIModel(AIModelInterface):
    def __init__(self, response="A practical response."):
        self.response = response
        self.calls = []

    def generate_response(self, system_prompt, messages):
        self.calls.append((system_prompt, messages))
        return self.response


class ChatServiceTests(TestCase):
    def test_lists_only_users_conversations_with_first_message_title(self):
        user = get_user_model().objects.create_user(username="owner", password="password")
        other_user = get_user_model().objects.create_user(
            username="other", password="password"
        )
        chat = Chat.objects.create(user=user)
        ChatMessage.objects.create(
            chat=chat,
            role=ChatMessage.Role.USER,
            content="  I need temporary housing.  ",
        )
        Chat.objects.create(user=other_user)

        conversations = ChatService(FakeAIModel()).list_conversations(user)

        self.assertEqual(conversations, [{"id": chat.pk, "title": "I need temporary housing."}])

    def test_gets_history_for_owned_conversation(self):
        user = get_user_model().objects.create_user(username="owner", password="password")
        chat = Chat.objects.create(user=user)
        ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.USER, content="Hello")
        ChatMessage.objects.create(
            chat=chat,
            role=ChatMessage.Role.ASSISTANT,
            content="How can I help?",
        )

        history = ChatService(FakeAIModel()).get_conversation_history(user, chat.pk)

        self.assertEqual(
            history,
            [
                {"role": ChatMessage.Role.USER, "content": "Hello"},
                {"role": ChatMessage.Role.ASSISTANT, "content": "How can I help?"},
            ],
        )

    def test_cannot_read_another_users_conversation(self):
        user = get_user_model().objects.create_user(username="owner", password="password")
        other_user = get_user_model().objects.create_user(
            username="other", password="password"
        )
        chat = Chat.objects.create(user=other_user)

        with self.assertRaises(ChatNotFoundError):
            ChatService(FakeAIModel()).get_conversation_history(user, chat.pk)

    def test_saves_new_conversation_and_response(self):
        model = FakeAIModel()
        reply = ChatService(model).send_message("  Where can I relocate?  ", session_key="browser")

        self.assertEqual(reply.content, "A practical response.")
        self.assertEqual(reply.chat.session_key, "browser")
        self.assertEqual(
            list(reply.chat.messages.values_list("role", "content")),
            [
                (ChatMessage.Role.USER, "Where can I relocate?"),
                (ChatMessage.Role.ASSISTANT, "A practical response."),
            ],
        )
        self.assertEqual(model.calls[0][1], [{"role": "user", "content": "Where can I relocate?"}])

    def test_follow_up_includes_prior_turns(self):
        model = FakeAIModel()
        service = ChatService(model)
        first_reply = service.send_message("I need housing.", session_key="browser")

        service.send_message(
            "I have a dog.",
            conversation_id=first_reply.chat_id,
            session_key="browser",
        )

        self.assertEqual(
            model.calls[1][1],
            [
                {"role": "user", "content": "I need housing."},
                {"role": "assistant", "content": "A practical response."},
                {"role": "user", "content": "I have a dog."},
            ],
        )

    def test_cannot_access_another_session_chat(self):
        chat = Chat.objects.create(session_key="first-browser")

        with self.assertRaises(ChatNotFoundError):
            ChatService(FakeAIModel()).send_message(
                "Hello", conversation_id=chat.pk, session_key="other-browser"
            )

    def test_rejects_empty_message_without_saving(self):
        with self.assertRaises(ChatValidationError):
            ChatService(FakeAIModel()).send_message("  ", session_key="browser")

        self.assertEqual(Chat.objects.count(), 0)

    def test_provider_failure_does_not_save_exchange(self):
        model = FakeAIModel()
        model.generate_response = self.__raise_provider_error

        with self.assertRaises(AIModelError):
            ChatService(model).send_message("Hello", session_key="browser")

        self.assertEqual(Chat.objects.count(), 0)

    def test_rejects_anonymous_message_without_session(self):
        with self.assertRaises(ChatValidationError):
            ChatService(FakeAIModel()).send_message("Hello", session_key="")

    def test_sends_only_recent_history_starting_with_user_turn(self):
        model = FakeAIModel()
        service = ChatService(model)
        chat_id = service.send_message("Turn 0", session_key="browser").chat_id
        for turn in range(1, 12):
            service.send_message(f"Turn {turn}", conversation_id=chat_id, session_key="browser")

        sent = model.calls[-1][1]
        self.assertEqual(len(sent), 21)
        self.assertEqual(sent[0], {"role": "user", "content": "Turn 1"})
        self.assertEqual(sent[-1], {"role": "user", "content": "Turn 11"})

    @staticmethod
    def __raise_provider_error(system_prompt, messages):
        raise AIModelError("Provider unavailable.")