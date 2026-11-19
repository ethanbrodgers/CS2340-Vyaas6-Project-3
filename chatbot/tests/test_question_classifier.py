# Verifies the decision layer that labels each chat message with a question type.
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from chatbot.services.question_classifier import QuestionClassifier
from chatbot.services.question_type import QuestionType
from chatbot.tests.support import FakeAIModel
from proj3.interfaces.ai_model_interface import AIModelConfigurationError, AIModelError


class FailingAIModel(FakeAIModel):
    """Fail every call, as when the provider is down."""

    def generate_response(self, system_prompt, messages):
        raise AIModelError("Provider unavailable.")


class QuestionClassifierTests(SimpleTestCase):
    def test_returns_the_type_for_each_label(self):
        for question_type in QuestionType:
            classifier = QuestionClassifier(FakeAIModel(question_type.value))

            self.assertEqual(classifier.classify("Hello"), question_type)

    def test_accepts_label_with_spacing_case_and_period(self):
        classifier = QuestionClassifier(FakeAIModel("  Creative.\n"))

        self.assertEqual(classifier.classify("Write a letter"), QuestionType.CREATIVE)

    def test_accepts_label_copied_with_list_formatting(self):
        for reply in ("factual:", "**factual**", "`factual`"):
            classifier = QuestionClassifier(FakeAIModel(reply))

            self.assertEqual(classifier.classify("When is the deadline?"), QuestionType.FACTUAL)

    def test_unknown_label_falls_back_with_warning(self):
        classifier = QuestionClassifier(FakeAIModel("This is a factual question."))

        with self.assertLogs("chatbot.services.question_classifier", level="WARNING") as logs:
            question_type = classifier.classify("When is the deadline?")

        self.assertEqual(question_type, QuestionClassifier.FALLBACK)
        self.assertIn("was not a known label", logs.output[0])

    def test_model_failure_falls_back_with_warning(self):
        classifier = QuestionClassifier(FailingAIModel())

        with self.assertLogs("chatbot.services.question_classifier", level="WARNING") as logs:
            question_type = classifier.classify("When is the deadline?")

        self.assertEqual(question_type, QuestionType.GENERAL)
        self.assertIn("Question type unavailable", logs.output[0])

    @override_settings(ANTHROPIC_CLASSIFIER_MODEL="", ANTHROPIC_MODEL="")
    def test_missing_model_setting_is_raised_not_hidden(self):
        with self.assertLogs("proj3.services.claude_ai_model", level="ERROR"):
            with self.assertRaises(AIModelConfigurationError):
                QuestionClassifier().classify("When is the deadline?")

    def test_creates_no_client_until_a_message_is_classified(self):
        with patch("chatbot.services.question_classifier.ClaudeAIModel") as model_class:
            QuestionClassifier()

        model_class.assert_not_called()

    def test_system_prompt_lists_every_label(self):
        model = FakeAIModel("factual")

        QuestionClassifier(model).classify("When is the deadline?")

        system_prompt = model.calls[0][0]
        for question_type in QuestionType:
            self.assertIn(f"{question_type.value}: the message", system_prompt)

    def test_system_prompt_saves_explanation_for_explicit_requests(self):
        model = FakeAIModel("general")

        QuestionClassifier(model).classify("How does the appeal process work?")

        self.assertIn("Choose explanation only when the user explicitly asks", model.calls[0][0])

    def test_falls_back_to_short_general_answers(self):
        self.assertEqual(QuestionClassifier.FALLBACK, QuestionType.GENERAL)

    def test_follow_up_sends_previous_message(self):
        model = FakeAIModel("creative")

        QuestionClassifier(model).classify("Turn that into a checklist.", "Why was I denied?")

        sent = model.calls[0][1][0]["content"]
        self.assertIn("<previous_message>\nWhy was I denied?\n</previous_message>", sent)
        self.assertIn("<new_message>\nTurn that into a checklist.\n</new_message>", sent)

    def test_first_message_sends_only_the_new_message(self):
        model = FakeAIModel("factual")

        QuestionClassifier(model).classify("When is the deadline?")

        self.assertNotIn("previous_message", model.calls[0][1][0]["content"])
