# Produces one cited assistant reply from a message and earlier turns, without saving anything.
import logging
from dataclasses import dataclass

from chatbot.interfaces.document_retriever_interface import (
    DocumentRetrievalError,
    DocumentRetrieverInterface,
)
from chatbot.models import ChatMessage
from chatbot.services.chat_prompt_builder import ChatPromptBuilder
from chatbot.services.citation_extractor import CitationExtractor
from chatbot.services.place_name_extractor import PlaceNameExtractor
from chatbot.services.question_classifier import QuestionClassifier
from chatbot.services.question_type import QuestionType
from chatbot.services.reply_timer import ReplyTimer
from chatbot.services.source_set import SourceSet
from chatbot.services.vector_db_retriever import VectorDBRetriever
from proj3.interfaces.ai_model_interface import AIModelError, AIModelInterface
from settings.models import UserSettings
from settings.services.user_settings_service import UserSettingsService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GeneratedReply:
    """A finished reply and what went into it."""

    content: str
    cited_sources: list
    source_set: SourceSet
    question_type: QuestionType
    timer: ReplyTimer
    # Places named in this turn, already removed from `content`.
    place_names: tuple = ()


class ReplyGenerator:
    """Search documents, pick the question type, and ask the model for a cited reply."""

    def __init__(
        self,
        ai_model: AIModelInterface,
        retriever: DocumentRetrieverInterface | None = None,
        prompt_builder: ChatPromptBuilder | None = None,
        classifier: QuestionClassifier | None = None,
    ):
        self.__ai_model = ai_model
        self.__retriever = retriever or VectorDBRetriever()
        self.__prompt_builder = prompt_builder or ChatPromptBuilder()
        self.__classifier = classifier or QuestionClassifier()
        self.__place_extractor = PlaceNameExtractor()

    def generate(self, message, history, user, timer=None):
        """Return a GeneratedReply for the message, given earlier role/content turns.

        Raises AIModelError when no usable reply comes back; the timer keeps the
        time spent up to the failure.
        """
        timer = timer or ReplyTimer()
        previous = self.__previous_user_message(history)
        with timer.timing(ReplyTimer.RETRIEVAL):
            source_set = self.__find_sources(self.__search_text(message, previous), user)
        with timer.timing(ReplyTimer.GENERATION):
            question_type = self.__classifier.classify(message, previous)
            content, cited_sources, place_names = self.__write_reply(
                message, history, source_set, question_type, user
            )
        return GeneratedReply(
            content, cited_sources, source_set, question_type, timer, tuple(place_names)
        )

    @staticmethod
    def __previous_user_message(history):
        for turn in reversed(history):
            if turn["role"] == ChatMessage.Role.USER:
                return turn["content"]
        return None

    @staticmethod
    def __search_text(message, previous):
        # Follow-ups like "What if they deny me?" need the previous question to find anything.
        # The new message goes first so it survives if the embedder cuts off long text.
        return f"{message}\n{previous}" if previous else message

    def __find_sources(self, search_text, user):
        try:
            return SourceSet(self.__retriever.retrieve(search_text, user))
        except DocumentRetrievalError:
            logger.warning("Answering without reference documents because search failed.")
            return SourceSet.unavailable()

    def __write_reply(self, message, history, source_set, question_type, user):
        system_prompt = self.__system_prompt(source_set, question_type, user)
        response = self.__ai_model.generate_response(
            system_prompt, self.__messages_for_model(message, history)
        )
        if not isinstance(response, str):
            raise AIModelError("The language model returned an unexpected response.")
        visible, place_names = self.__place_extractor.extract(response)
        content, cited_sources = CitationExtractor(source_set).extract(visible)
        if not content:
            raise AIModelError("The language model returned an empty response.")
        return content, cited_sources, place_names

    def __system_prompt(self, source_set, question_type, user):
        address, length = self.__prompt_lines(user)
        return self.__prompt_builder.build(source_set, question_type, address, length)

    @staticmethod
    def __prompt_lines(user):
        if not getattr(user, "is_authenticated", False):
            return "", UserSettings.length_instruction_for(UserSettings.AVERAGE)
        row = UserSettingsService().for_user(user)
        return row.address_instruction(), row.length_instruction()

    @classmethod
    def __messages_for_model(cls, message, history):
        turns = [cls.__without_old_citations(turn) for turn in history]
        return turns + [{"role": ChatMessage.Role.USER, "content": message}]

    @staticmethod
    def __without_old_citations(turn):
        # Old [n] markers refer to earlier sources and would clash with this message's numbering.
        if turn["role"] != ChatMessage.Role.ASSISTANT:
            return turn
        return {"role": turn["role"], "content": CitationExtractor.strip_markers(turn["content"])}
