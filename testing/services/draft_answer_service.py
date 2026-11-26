# Asks the chatbot a test question so its reply can be edited into the test's ideal answer.
import logging
import re

from chatbot.services.citation_extractor import CitationExtractor
from chatbot.services.reply_generator import ReplyGenerator
from proj3.interfaces.ai_model_interface import AIModelConfigurationError, AIModelError
from proj3.services.claude_ai_model import ClaudeAIModel
from testing.errors import ChatTestGenerationError
from testing.services.chat_test_service import ChatTestService

logger = logging.getLogger(__name__)


class DraftAnswerService:
    """Draft an ideal answer from the chatbot's own reply, without saving anything."""

    __GENERATION_ERROR = (
        "The assistant could not generate an answer. Try again or write the ideal answer yourself."
    )
    __TRAILING_SPACES = re.compile(r"[ \t]+$", re.MULTILINE)
    __EXTRA_BLANK_LINES = re.compile(r"\n{3,}")

    def __init__(self, reply_generator=None, test_service=None):
        self.__reply_generator = reply_generator or ReplyGenerator(ClaudeAIModel())
        self.__test_service = test_service or ChatTestService()

    def draft(self, payload):
        """Return the chatbot's answer to the payload's `question`, without citation markers."""
        question = self.__test_service.clean_field(payload, "question")
        return self.__tidied(self.__generate(question))

    def __generate(self, question):
        # Asked signed-out with no history, the same way ChatTestRunner asks stored tests.
        try:
            return self.__reply_generator.generate(question, [], user=None).content
        except AIModelConfigurationError:
            raise
        except AIModelError as error:
            logger.warning("Could not draft an ideal answer: %s", error)
            raise ChatTestGenerationError(self.__GENERATION_ERROR) from error

    @classmethod
    def __tidied(cls, content):
        text = cls.__TRAILING_SPACES.sub("", CitationExtractor.strip_markers(content))
        return cls.__EXTRA_BLANK_LINES.sub("\n\n", text).strip()
