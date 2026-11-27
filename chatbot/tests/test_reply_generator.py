# Verifies that ReplyGenerator produces a cited, typed reply without saving anything.
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from chatbot.models import Chat
from chatbot.services.question_type import QuestionType
from chatbot.services.reply_generator import ReplyGenerator
from chatbot.services.reply_timer import ReplyTimer
from chatbot.tests.support import (
    FailingRetriever,
    FakeAIModel,
    FakeRetriever,
    RecordingClassifier,
    stub_fragment,
)
from proj3.interfaces.ai_model_interface import AIModelError
from settings.models import UserSettings


class ReplyGeneratorTests(TestCase):
    def setUp(self):
        self.retriever = FakeRetriever([stub_fragment(3, "Apply within 60 days.")])
        self.classifier = RecordingClassifier(QuestionType.FACTUAL)

    def test_returns_cited_reply_with_question_type(self):
        model = FakeAIModel("You have 60 days [1].")

        reply = self.__generator(model).generate("What is the deadline?", [], user=None)

        self.assertEqual(reply.content, "You have 60 days [1].")
        self.assertEqual([source.number for source in reply.cited_sources], [1])
        self.assertEqual(reply.question_type, QuestionType.FACTUAL)
        self.assertIn(QuestionType.FACTUAL.instructions, model.calls[0][0])
        self.assertEqual(Chat.objects.count(), 0)

    def test_prompt_uses_saved_name_and_length(self):
        user = get_user_model().objects.create_user(username="ada", password="password")
        UserSettings.objects.create(
            user=user,
            display_name="Ada",
            response_length=UserSettings.DETAILED,
        )
        model = FakeAIModel("Apply soon [1].")

        self.__generator(model).generate("Where do I apply?", [], user=user)

        prompt = model.calls[0][0]
        self.assertIn('call them "Ada"', prompt)
        self.assertIn("Write at most 20 sentences", prompt)

    def test_guest_prompt_uses_the_default_length_and_no_name(self):
        model = FakeAIModel("Apply soon [1].")

        self.__generator(model).generate("Where do I apply?", [], user=None)

        prompt = model.calls[0][0]
        self.assertIn("Write at most 10 sentences", prompt)
        self.assertNotIn("call them", prompt)

    def test_follow_up_uses_previous_user_message(self):
        history = [
            {"role": "user", "content": "Why was I denied?"},
            {"role": "assistant", "content": "Because of income [1]."},
        ]
        model = FakeAIModel()

        self.__generator(model).generate("Make that a checklist.", history, user=None)

        self.assertEqual(self.classifier.calls, [("Make that a checklist.", "Why was I denied?")])
        self.assertEqual(self.retriever.calls[0][0], "Make that a checklist.\nWhy was I denied?")
        self.assertEqual(model.calls[0][1][1], {"role": "assistant", "content": "Because of income."})

    def test_records_retrieval_and_generation_time(self):
        timer = ReplyTimer()

        reply = self.__generator(FakeAIModel()).generate("Hi", [], user=None, timer=timer)

        self.assertIs(reply.timer, timer)
        self.assertGreaterEqual(timer.milliseconds(ReplyTimer.RETRIEVAL), 0)
        self.assertGreaterEqual(timer.total_ms, timer.milliseconds(ReplyTimer.GENERATION))

    def test_search_failure_still_answers(self):
        generator = ReplyGenerator(FakeAIModel(), FailingRetriever(), classifier=self.classifier)

        reply = generator.generate("Help", [], user=None)

        self.assertFalse(reply.source_set.available)

    def test_empty_reply_raises(self):
        with self.assertRaises(AIModelError):
            self.__generator(FakeAIModel("[9]")).generate("Hi", [], user=None)

    def test_returns_place_names_separately_from_the_reply(self):
        model = FakeAIModel('Apply in Raleigh [1].\n<places>["Raleigh, NC"]</places>')

        reply = self.__generator(model).generate("Where do I apply?", [], user=None)

        self.assertEqual(reply.content, "Apply in Raleigh [1].")
        self.assertEqual(reply.place_names, ("Raleigh, NC",))
        self.assertEqual([source.number for source in reply.cited_sources], [1])

    def test_reply_without_place_list_has_no_place_names(self):
        reply = self.__generator(FakeAIModel("Apply soon.")).generate("Hi", [], user=None)

        self.assertEqual(reply.place_names, ())

    def test_reply_of_only_a_place_list_raises(self):
        with self.assertRaises(AIModelError):
            self.__generator(FakeAIModel('<places>["Raleigh, NC"]</places>')).generate(
                "Hi", [], user=None
            )

    def __generator(self, model):
        return ReplyGenerator(model, self.retriever, classifier=self.classifier)


class ReplyTimerTests(SimpleTestCase):
    @patch("chatbot.services.reply_timer.time.perf_counter", side_effect=[0.0, 1.0, 1.5])
    def test_keeps_stage_time_when_the_stage_fails(self, perf_counter):
        timer = ReplyTimer()

        with self.assertRaises(RuntimeError):
            with timer.timing(ReplyTimer.GENERATION):
                raise RuntimeError("boom")

        self.assertEqual(timer.milliseconds(ReplyTimer.GENERATION), 500)

    def test_unrun_stage_is_zero(self):
        self.assertEqual(ReplyTimer().milliseconds(ReplyTimer.RETRIEVAL), 0)
