# Verifies that stored tests run in parallel, get scored, and fail one at a time.
import threading

from django.test import SimpleTestCase, TestCase, override_settings

from chatbot.models import Chat, ChatMessage, QueryDiagnostic
from documents.tests.support import FailingEmbedder
from proj3.interfaces.ai_model_interface import AIModelError
from testing.services.answer_scorer import AnswerScorer
from testing.services.chat_test_runner import ChatTestRunner
from testing.tests.support import FakeReplyGenerator, KeywordEmbedder, save_chat_test


class FixedScorer(AnswerScorer):
    """Give every answer the same raw score."""

    def __init__(self, raw_score, threshold):
        super().__init__(threshold=threshold)
        self.raw_score = raw_score

    def score(self, answer, ideal_answer):
        return self.raw_score


class ChatTestRunnerTests(TestCase):
    def setUp(self):
        self.scorer = AnswerScorer(KeywordEmbedder("60 days"), threshold=0.75)

    def test_scores_each_answer_and_counts_passes_and_failures(self):
        tests = [save_chat_test("Good", "Q1"), save_chat_test("Bad", "Q2")]
        generator = FakeReplyGenerator({"Q1": "You have 60 days [1].", "Q2": "Call FEMA."})

        summary = ChatTestRunner(generator, self.scorer).run(tests)

        good, bad = summary["results"]
        self.assertEqual((good["name"], good["score"], good["passed"]), ("Good", 1.0, True))
        self.assertEqual((bad["score"], bad["passed"], bad["error"]), (0.0, False, None))
        self.assertEqual(good["question_type"], "Factual lookup")
        self.assertEqual((summary["passed"], summary["failed"], summary["errors"]), (1, 1, 0))
        self.assertEqual(summary["threshold"], 0.75)

    def test_pass_or_fail_matches_the_rounded_score_shown(self):
        test = save_chat_test("Edge", "Q1")
        scorer = FixedScorer(0.7496, threshold=0.75)

        result = ChatTestRunner(FakeReplyGenerator({"Q1": "An answer."}), scorer).run([test])

        self.assertEqual(result["results"][0]["score"], 0.75)
        self.assertTrue(result["results"][0]["passed"])

    def test_one_failed_test_does_not_stop_the_others(self):
        tests = [save_chat_test("Broken", "Q1"), save_chat_test("Fine", "Q2")]
        generator = FakeReplyGenerator({"Q1": AIModelError("down"), "Q2": "60 days."})

        with self.assertLogs("testing.services.chat_test_runner", level="WARNING"):
            summary = ChatTestRunner(generator, self.scorer).run(tests)

        broken, fine = summary["results"]
        self.assertEqual(broken["error"], "The assistant could not generate an answer.")
        self.assertIsNone(broken["score"])
        self.assertTrue(fine["passed"])
        self.assertEqual((summary["passed"], summary["failed"], summary["errors"]), (1, 0, 1))

    def test_scoring_failure_keeps_the_answer(self):
        test = save_chat_test("Unscored", "Q1")
        scorer = AnswerScorer(FailingEmbedder(), threshold=0.75)

        with self.assertLogs("testing.services.chat_test_runner", level="ERROR"):
            result = ChatTestRunner(FakeReplyGenerator({"Q1": "Hi"}), scorer).run([test])

        self.assertEqual(result["results"][0]["answer"], "Hi")
        self.assertEqual(result["results"][0]["error"], "The answer could not be scored.")

    def test_runs_tests_at_the_same_time(self):
        tests = [save_chat_test(f"T{number}", f"Q{number}") for number in range(3)]
        # Every worker waits here until all three arrive, so a one-at-a-time run would time out.
        barrier = threading.Barrier(3, timeout=5)
        generator = FakeReplyGenerator({test.question: "60 days" for test in tests}, barrier.wait)

        summary = ChatTestRunner(generator, self.scorer, max_parallel=3).run(tests)

        self.assertEqual(summary["errors"], 0)

    def test_asks_as_a_signed_out_user_with_no_history_and_saves_nothing(self):
        generator = FakeReplyGenerator({"Q1": "60 days"})

        ChatTestRunner(generator, self.scorer).run([save_chat_test("T", "Q1")])

        self.assertEqual(generator.calls, [("Q1", [], None)])
        self.assertFalse(Chat.objects.exists() or ChatMessage.objects.exists())
        self.assertFalse(QueryDiagnostic.objects.exists())

    def test_empty_run_returns_no_results(self):
        summary = ChatTestRunner(FakeReplyGenerator({}), self.scorer).run([])

        self.assertEqual(summary["results"], [])


class AnswerScorerTests(SimpleTestCase):
    def test_compares_text_without_citation_markers_or_extra_spaces(self):
        embedder = KeywordEmbedder("60 days")

        AnswerScorer(embedder).score("Apply  within 60 days [1][2].", "Apply within 60 days.")

        self.assertEqual(embedder.calls, [["Apply within 60 days.", "Apply within 60 days."]])

    @override_settings(TESTING_PASS_THRESHOLD=0.9)
    def test_uses_the_threshold_setting_by_default(self):
        scorer = AnswerScorer(KeywordEmbedder("x"))

        self.assertEqual(scorer.threshold, 0.9)
        self.assertTrue(scorer.passes(0.9))
        self.assertFalse(scorer.passes(0.89))
