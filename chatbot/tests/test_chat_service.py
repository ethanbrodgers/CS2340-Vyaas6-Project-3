# Verifies chat service behavior and conversation persistence.
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.models import UserProfile
from chatbot.models import Chat, ChatMessage
from chatbot.errors import ChatNotFoundError, ChatValidationError
from chatbot.services.question_type import QuestionType
from chatbot.tests.support import (
    FailingRetriever,
    FakeAIModel,
    FakeRetriever,
    RecordingLocationService,
    fixed_classifier,
    make_chat_service,
    save_document_with_fragments,
)
from map.models import ChatLocation
from proj3.interfaces.ai_model_interface import AIModelError
from todo.models import TodoReplyCheck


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

        conversations = make_chat_service(FakeAIModel()).list_conversations(user)

        self.assertEqual(conversations, [{"id": chat.pk, "title": "I need temporary housing."}])

    def test_gets_history_for_owned_conversation(self):
        user = get_user_model().objects.create_user(username="owner", password="password")
        chat = Chat.objects.create(user=user)
        question = ChatMessage.objects.create(
            chat=chat, role=ChatMessage.Role.USER, content="Hello"
        )
        answer = ChatMessage.objects.create(
            chat=chat,
            role=ChatMessage.Role.ASSISTANT,
            content="How can I help?",
        )

        history = make_chat_service(FakeAIModel()).get_conversation_history(user, chat.pk)

        self.assertEqual(
            history,
            [
                {
                    "id": question.pk,
                    "role": "user",
                    "content": "Hello",
                    "sources": [],
                    "warning": None,
                },
                {
                    "id": answer.pk,
                    "role": "assistant",
                    "content": "How can I help?",
                    "sources": [],
                    "warning": None,
                },
            ],
        )

    def test_cannot_read_another_users_conversation(self):
        user = get_user_model().objects.create_user(username="owner", password="password")
        other_user = get_user_model().objects.create_user(
            username="other", password="password"
        )
        chat = Chat.objects.create(user=other_user)

        with self.assertRaises(ChatNotFoundError):
            make_chat_service(FakeAIModel()).get_conversation_history(user, chat.pk)

    def test_deletes_owned_conversation_and_messages(self):
        user = get_user_model().objects.create_user(username="owner", password="password")
        chat = Chat.objects.create(user=user)
        ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.USER, content="Hello")

        make_chat_service(FakeAIModel()).delete_conversation(user, chat.pk)

        self.assertFalse(Chat.objects.filter(pk=chat.pk).exists())
        self.assertFalse(ChatMessage.objects.filter(chat_id=chat.pk).exists())

    def test_cannot_delete_another_users_conversation(self):
        user = get_user_model().objects.create_user(username="owner", password="password")
        other_user = get_user_model().objects.create_user(
            username="other", password="password"
        )
        chat = Chat.objects.create(user=other_user)

        with self.assertRaises(ChatNotFoundError):
            make_chat_service(FakeAIModel()).delete_conversation(user, chat.pk)
        self.assertTrue(Chat.objects.filter(pk=chat.pk).exists())

    def test_saves_new_conversation_and_response(self):
        model = FakeAIModel()
        reply = make_chat_service(model).send_message("  Where can I relocate?  ", session_key="browser")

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
        service = make_chat_service(model)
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
            make_chat_service(FakeAIModel()).send_message(
                "Hello", conversation_id=chat.pk, session_key="other-browser"
            )

    def test_rejects_empty_message_without_saving(self):
        with self.assertRaises(ChatValidationError):
            make_chat_service(FakeAIModel()).send_message("  ", session_key="browser")

        self.assertEqual(Chat.objects.count(), 0)

    def test_provider_failure_does_not_save_exchange(self):
        model = FakeAIModel()
        model.generate_response = self.__raise_provider_error

        with self.assertRaises(AIModelError):
            make_chat_service(model).send_message("Hello", session_key="browser")

        self.assertEqual(Chat.objects.count(), 0)

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_signed_in_send_starts_memory_extraction(self, thread_cls):
        user = get_user_model().objects.create_user(username="owner", password="password")
        reply = make_chat_service(FakeAIModel()).send_message(
            "  Flood water entered my house.  ",
            user=user,
        )

        thread_cls.assert_called_once()
        self.assertTrue(thread_cls.call_args.kwargs["daemon"])
        self.assertEqual(
            thread_cls.call_args.kwargs["args"],
            (user.pk, reply.chat_id, reply.pk, "Flood water entered my house.", reply.content),
        )
        thread_cls.return_value.start.assert_called_once()

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_user_reply_starts_a_pending_todo_check(self, thread_cls):
        reply = make_chat_service(FakeAIModel()).send_message("Hello", user=self.__user("owner"))

        self.assertEqual(TodoReplyCheck.objects.get().message_id, reply.pk)

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_developer_and_guest_replies_get_no_todo_check(self, thread_cls):
        developer = self.__user("developer")
        UserProfile.objects.create(user=developer, role=UserProfile.DEVELOPER)
        service = make_chat_service(FakeAIModel())

        service.send_message("Hello", user=developer)
        service.send_message("Hello", session_key="browser")

        self.assertFalse(TodoReplyCheck.objects.exists())

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_guest_send_does_not_extract_memory(self, thread_cls):
        make_chat_service(FakeAIModel()).send_message("Hello", session_key="browser")

        thread_cls.assert_not_called()

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_provider_failure_does_not_extract_memory(self, thread_cls):
        model = FakeAIModel()
        model.generate_response = self.__raise_provider_error

        with self.assertRaises(AIModelError):
            make_chat_service(model).send_message("Hello", user=self.__user("owner"))

        thread_cls.assert_not_called()

    @patch("chatbot.services.chat_service.close_old_connections")
    @patch(
        "chatbot.services.chat_service.ChatMemory.extract_memory",
        side_effect=RuntimeError("boom"),
    )
    def test_memory_extraction_failure_is_logged(self, extract_memory, close_connections):
        user = self.__user("owner")

        with self.assertLogs("chatbot.services.chat_service", level="ERROR") as logs:
            make_chat_service(FakeAIModel())._ChatService__process_turn_in_background(
                user.pk,
                None,
                None,
                "Hello",
                "Reply",
            )

        self.assertTrue(any("Could not save chat memory" in message for message in logs.output))
        extract_memory.assert_called_once()
        close_connections.assert_called()

    def test_rejects_anonymous_message_without_session(self):
        with self.assertRaises(ChatValidationError):
            make_chat_service(FakeAIModel()).send_message("Hello", session_key="")

    def test_sends_only_recent_history_starting_with_user_turn(self):
        model = FakeAIModel()
        service = make_chat_service(model)
        chat_id = service.send_message("Turn 0", session_key="browser").chat_id
        for turn in range(1, 12):
            service.send_message(f"Turn {turn}", conversation_id=chat_id, session_key="browser")

        sent = model.calls[-1][1]
        self.assertEqual(len(sent), 21)
        self.assertEqual(sent[0], {"role": "user", "content": "Turn 1"})
        self.assertEqual(sent[-1], {"role": "user", "content": "Turn 11"})

    @staticmethod
    def __user(username):
        return get_user_model().objects.create_user(username=username, password="password")

    @staticmethod
    def __raise_provider_error(system_prompt, messages):
        raise AIModelError("Provider unavailable.")

class ChatServiceLocationTests(TestCase):
    PLACE_REPLY = 'Apply in Raleigh.\n<places>["Raleigh, NC", "Asheville, NC"]</places>'

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="owner", password="password")
        self.locations = RecordingLocationService()

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_signed_in_reply_saves_its_places_as_pending(self, thread_cls):
        reply = self.__send("Moving from Asheville to Raleigh.")

        self.assertEqual(
            list(ChatLocation.objects.values_list("name", "status", "message_id")),
            [("Raleigh, NC", "pending", reply.pk), ("Asheville, NC", "pending", reply.pk)],
        )

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_place_list_never_reaches_saved_or_returned_text(self, thread_cls):
        reply = self.__send("Moving from Asheville to Raleigh.")

        self.assertEqual(reply.content, "Apply in Raleigh.")
        self.assertNotIn("<places>", "".join(ChatMessage.objects.values_list("content", flat=True)))
        self.assertEqual(thread_cls.call_args.kwargs["args"][4], "Apply in Raleigh.")

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_place_named_twice_is_stored_once(self, thread_cls):
        reply = self.__send("Moving from Asheville to Raleigh.")
        self.__send("Tell me more.", conversation_id=reply.chat_id)

        self.assertEqual(ChatLocation.objects.filter(chat_id=reply.chat_id).count(), 2)

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_guest_reply_saves_no_places(self, thread_cls):
        make_chat_service(
            FakeAIModel(self.PLACE_REPLY), location_service=self.locations
        ).send_message("Moving to Raleigh.", session_key="browser")

        self.assertEqual(ChatLocation.objects.count(), 0)

    @patch("chatbot.services.chat_service.close_old_connections")
    def test_background_step_looks_up_locations_before_memory(self, close_connections):
        order = []
        self.locations.resolve_pending = lambda chat_id: order.append(("locations", chat_id))
        service = make_chat_service(FakeAIModel(), location_service=self.locations)

        with patch(
            "chatbot.services.chat_service.ChatMemory.extract_memory",
            side_effect=lambda *args: order.append(("memory",)),
        ):
            service._ChatService__process_turn_in_background(self.user.pk, 7, 9, "Hello", "Reply")

        self.assertEqual(order[:2], [("locations", 7), ("memory",)])

    @patch("chatbot.services.chat_service.close_old_connections")
    def test_location_lookup_failure_is_logged_and_memory_still_runs(self, close_connections):
        self.locations.resolve_pending = Mock(side_effect=RuntimeError("boom"))
        service = make_chat_service(FakeAIModel(), location_service=self.locations)

        with patch("chatbot.services.chat_service.ChatMemory.extract_memory") as extract_memory:
            with self.assertLogs("chatbot.services.chat_service", level="ERROR") as logs:
                service._ChatService__process_turn_in_background(self.user.pk, 7, 9, "Hello", "Reply")

        self.assertTrue(any("Could not save map locations" in line for line in logs.output))
        extract_memory.assert_called_once()

    def __send(self, message, conversation_id=None):
        return make_chat_service(
            FakeAIModel(self.PLACE_REPLY), location_service=self.locations
        ).send_message(message, conversation_id=conversation_id, user=self.user)


class ChatServiceSourceTests(TestCase):
    def setUp(self):
        self.housing = save_document_with_fragments("Housing guide", "Apply for shelter.")
        self.loans = save_document_with_fragments("Loan guide", "Low interest loans.")
        self.retriever = FakeRetriever(self.housing + self.loans)

    def test_sends_numbered_sources_to_the_model(self):
        model = FakeAIModel()

        make_chat_service(model, self.retriever).send_message("Where can I stay?", session_key="b")

        system_prompt = model.calls[0][0]
        self.assertIn('<source number="1">\nTitle: Housing guide', system_prompt)
        self.assertIn('<source number="2">\nTitle: Loan guide', system_prompt)
        self.assertEqual(self.retriever.calls[0][0], "Where can I stay?")

    def test_saves_and_returns_only_valid_citations(self):
        model = FakeAIModel("Apply first [2]. Then wait [9].")

        reply = make_chat_service(model, self.retriever).send_message("Help", session_key="b")

        self.assertEqual(reply.content, "Apply first [2]. Then wait.")
        self.assertEqual(
            reply.as_dict()["sources"],
            [{"number": 2, "title": "Loan guide", "url": f"/documents/{self.loans[0].document_id}/view/"}],
        )
        self.assertIsNone(reply.as_dict()["warning"])

    def test_no_matches_gives_no_sources_or_warning(self):
        model = FakeAIModel()

        reply = make_chat_service(model, FakeRetriever()).send_message("Hello", session_key="b")

        self.assertIn("No passages", model.calls[0][0])
        self.assertEqual(reply.as_dict()["sources"], [])
        self.assertIsNone(reply.as_dict()["warning"])

    def test_search_failure_still_answers_with_warning(self):
        model = FakeAIModel("General guidance [1].")

        reply = make_chat_service(model, FailingRetriever()).send_message("Help", session_key="b")

        self.assertEqual(reply.content, "General guidance.")
        self.assertTrue(reply.sources_unavailable)
        self.assertEqual(reply.as_dict()["warning"], ChatMessage.SOURCES_UNAVAILABLE_WARNING)
        self.assertIn("could not be searched", model.calls[0][0])

    def test_reply_of_only_invalid_markers_is_rejected(self):
        with self.assertRaises(AIModelError):
            make_chat_service(FakeAIModel("[7]"), self.retriever).send_message("Hi", session_key="b")

        self.assertEqual(Chat.objects.count(), 0)

    def test_history_sent_to_model_drops_old_citation_markers(self):
        model = FakeAIModel("Apply first [1].")
        service = make_chat_service(model, self.retriever)
        chat_id = service.send_message("Help", session_key="b").chat_id

        service.send_message("More?", conversation_id=chat_id, session_key="b")

        self.assertEqual(model.calls[1][1][1], {"role": "assistant", "content": "Apply first."})

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_memory_extraction_gets_reply_without_citation_markers(self, thread_cls):
        user = get_user_model().objects.create_user(username="owner", password="password")
        reply = make_chat_service(FakeAIModel("Apply first [1]."), self.retriever).send_message(
            "Help", user=user
        )

        self.assertEqual(
            thread_cls.call_args.kwargs["args"],
            (user.pk, reply.chat_id, reply.pk, "Help", "Apply first."),
        )

    @patch("chatbot.services.chat_service.threading.Thread")
    def test_history_includes_saved_sources(self, thread_cls):
        user = get_user_model().objects.create_user(username="owner", password="password")
        service = make_chat_service(FakeAIModel("Apply first [1]."), self.retriever)
        chat_id = service.send_message("Help", user=user).chat_id

        history = service.get_conversation_history(user, chat_id)

        self.assertEqual(history[1]["sources"][0]["title"], "Housing guide")

    def test_citation_keeps_title_after_document_is_deleted(self):
        reply = make_chat_service(FakeAIModel("Apply [1]."), self.retriever).send_message(
            "Help", session_key="b"
        )

        self.housing[0].document.delete()

        self.assertEqual(
            reply.as_dict()["sources"], [{"number": 1, "title": "Housing guide", "url": None}]
        )

    def test_follow_up_searches_with_new_and_previous_question(self):
        service = make_chat_service(FakeAIModel(), self.retriever)
        chat_id = service.send_message("I need housing.", session_key="b").chat_id

        service.send_message("What if they deny me?", conversation_id=chat_id, session_key="b")

        self.assertEqual(self.retriever.calls[0][0], "I need housing.")
        self.assertEqual(self.retriever.calls[1][0], "What if they deny me?\nI need housing.")

    def test_saves_question_type_on_reply_only(self):
        classifier = fixed_classifier(QuestionType.CREATIVE)
        service = make_chat_service(FakeAIModel(), self.retriever, classifier=classifier)

        reply = service.send_message("Write a letter to my landlord.", session_key="b")

        reply.refresh_from_db()
        self.assertEqual(reply.question_type, QuestionType.CREATIVE)
        user_turn = reply.chat.messages.get(role=ChatMessage.Role.USER)
        self.assertEqual(user_turn.question_type, "")
        self.assertNotIn("question_type", reply.as_dict())

    def test_follow_up_classifies_with_previous_question(self):
        classifier = fixed_classifier()
        service = make_chat_service(FakeAIModel(), self.retriever, classifier=classifier)
        chat_id = service.send_message("Why was I denied?", session_key="b").chat_id

        service.send_message("Make that a checklist.", conversation_id=chat_id, session_key="b")

        self.assertEqual(classifier.calls[1], ("Make that a checklist.", "Why was I denied?"))


class ChatModelTests(TestCase):
    def test_latest_user_message_skips_assistant_turns(self):
        chat = Chat.objects.create(session_key="b")
        ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.USER, content="First")
        ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.USER, content="Second")
        ChatMessage.objects.create(chat=chat, role=ChatMessage.Role.ASSISTANT, content="Reply")

        self.assertEqual(chat.get_latest_user_message(), "Second")

    def test_latest_user_message_is_none_for_new_chat(self):
        self.assertIsNone(Chat(session_key="b").get_latest_user_message())
        self.assertIsNone(Chat.objects.create(session_key="b").get_latest_user_message())
