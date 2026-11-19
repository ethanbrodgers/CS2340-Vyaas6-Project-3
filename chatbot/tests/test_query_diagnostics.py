# Verifies anonymized diagnostic rows written during a chat attempt.
from django.test import TestCase

from chatbot.errors import ChatNotFoundError, ChatValidationError
from chatbot.models import Chat, ChatMessage, QueryDiagnostic
from chatbot.tests.support import (
    FailingRetriever,
    FakeAIModel,
    FakeRetriever,
    make_chat_service,
)
from proj3.interfaces.ai_model_interface import AIModelError


class QueryDiagnosticsRecordingTests(TestCase):
    def test_saved_reply_records_success_and_response_time(self):
        reply = make_chat_service(FakeAIModel(), FakeRetriever()).send_message(
            "Where can I stay?", session_key="browser"
        )

        diagnostic = QueryDiagnostic.objects.get()
        self.assertEqual(diagnostic.outcome, QueryDiagnostic.Outcome.SUCCEEDED)
        self.assertEqual(diagnostic.total_ms, reply.response_time_ms)
        self.assertGreaterEqual(diagnostic.retrieval_ms, 0)
        self.assertGreaterEqual(diagnostic.generation_ms, 0)

    def test_model_failure_records_failure_without_messages(self):
        model = FakeAIModel()
        model.generate_response = self.__raise_provider_error

        with self.assertRaises(AIModelError):
            make_chat_service(model).send_message("Hello", session_key="browser")

        diagnostic = QueryDiagnostic.objects.get()
        self.assertEqual(diagnostic.outcome, QueryDiagnostic.Outcome.MODEL_FAILED)
        self.assertIsNone(diagnostic.total_ms)
        self.assertGreaterEqual(diagnostic.retrieval_ms, 0)
        self.assertGreaterEqual(diagnostic.generation_ms, 0)
        self.assertEqual(Chat.objects.count(), 0)
        self.assertEqual(ChatMessage.objects.count(), 0)

    def test_search_failure_records_unavailable_and_saves_reply(self):
        reply = make_chat_service(FakeAIModel(), FailingRetriever()).send_message(
            "Help", session_key="browser"
        )

        diagnostic = QueryDiagnostic.objects.get()
        self.assertEqual(diagnostic.outcome, QueryDiagnostic.Outcome.RETRIEVAL_UNAVAILABLE)
        self.assertEqual(diagnostic.total_ms, reply.response_time_ms)
        self.assertTrue(reply.sources_unavailable)
        self.assertEqual(ChatMessage.objects.count(), 2)

    def test_empty_message_writes_no_diagnostic_row(self):
        with self.assertRaises(ChatValidationError):
            make_chat_service(FakeAIModel()).send_message("  ", session_key="browser")

        self.assertEqual(QueryDiagnostic.objects.count(), 0)
        self.assertEqual(Chat.objects.count(), 0)

    def test_missing_conversation_writes_no_diagnostic_row(self):
        chat = Chat.objects.create(session_key="other")

        with self.assertRaises(ChatNotFoundError):
            make_chat_service(FakeAIModel()).send_message(
                "Hello", conversation_id=chat.pk, session_key="browser"
            )

        self.assertEqual(QueryDiagnostic.objects.count(), 0)
        self.assertEqual(ChatMessage.objects.count(), 0)

    @staticmethod
    def __raise_provider_error(system_prompt, messages):
        raise AIModelError("Provider unavailable.")
