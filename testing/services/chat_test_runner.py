# Answers stored chatbot tests in parallel and scores each answer against its ideal answer.
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from django.conf import settings
from django.db import connections

from chatbot.services.reply_generator import ReplyGenerator
from proj3.interfaces.ai_model_interface import AIModelError
from proj3.services.claude_ai_model import ClaudeAIModel
from testing.services.answer_scorer import AnswerScorer

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatTestResult:
    """The outcome of one test: its answer and score, or the error that stopped it."""

    test: dict
    answer: str = ""
    question_type: str = ""
    sources: tuple = ()
    score: float | None = None
    passed: bool = False
    error: str | None = None

    def as_dict(self):
        """Return the test's fields together with this run's outcome."""
        return {
            **self.test,
            "answer": self.answer,
            "question_type": self.question_type,
            "sources": list(self.sources),
            "score": self.score,
            "passed": self.passed,
            "error": self.error,
        }


class ChatTestRunner:
    """Run tests through the same reply pipeline as the chat, without saving a chat."""

    __GENERATION_ERROR = "The assistant could not generate an answer."
    __SCORING_ERROR = "The answer could not be scored."

    def __init__(self, reply_generator=None, scorer=None, max_parallel=None):
        self.__reply_generator = reply_generator or ReplyGenerator(ClaudeAIModel())
        self.__scorer = scorer or AnswerScorer()
        self.__max_parallel = max_parallel or settings.TESTING_MAX_PARALLEL

    def run(self, tests):
        """Answer and score each ChatTest, returning the results and pass, fail, and error counts."""
        results = self.__run_all([test.as_dict() for test in tests])
        return {
            "threshold": self.__scorer.threshold,
            "results": [result.as_dict() for result in results],
            "passed": sum(result.passed for result in results),
            "failed": sum(not result.passed and not result.error for result in results),
            "errors": sum(bool(result.error) for result in results),
        }

    def __run_all(self, tests):
        if not tests:
            return []
        with ThreadPoolExecutor(max_workers=min(self.__max_parallel, len(tests))) as pool:
            return list(pool.map(self.__run_in_worker, tests))

    def __run_in_worker(self, test):
        try:
            return self.__run_one(test)
        finally:
            # Each worker thread opens its own database connection; close it when done.
            connections.close_all()

    def __run_one(self, test):
        # Signed-out search, so a developer's saved chat memories never affect results.
        try:
            reply = self.__reply_generator.generate(test["question"], [], user=None)
        except AIModelError:
            logger.warning("Chat test %s got no answer from the assistant.", test["id"])
            return ChatTestResult(test, error=self.__GENERATION_ERROR)
        except Exception:
            logger.exception("Chat test %s failed while generating an answer.", test["id"])
            return ChatTestResult(test, error=self.__GENERATION_ERROR)
        return self.__scored(test, reply)

    def __scored(self, test, reply):
        answered = {
            "answer": reply.content,
            "question_type": reply.question_type.label,
            "sources": tuple(source.document.title for source in reply.cited_sources),
        }
        try:
            # Rounded before judging, so the pass or fail always agrees with the score shown.
            score = round(self.__scorer.score(reply.content, test["ideal_answer"]), 3)
        except Exception:
            logger.exception("Chat test %s could not be scored.", test["id"])
            return ChatTestResult(test, **answered, error=self.__SCORING_ERROR)
        return ChatTestResult(test, **answered, score=score, passed=self.__scorer.passes(score))
