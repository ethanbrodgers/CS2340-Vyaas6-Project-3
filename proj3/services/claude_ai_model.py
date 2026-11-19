# Wraps Anthropic Claude so the app can generate assistant responses consistently.
import logging

from django.conf import settings

from proj3.interfaces.ai_model_interface import (
    AIModelConfigurationError,
    AIModelError,
    AIModelInterface,
)

logger = logging.getLogger(__name__)


class ClaudeAIModel(AIModelInterface):
    """Generate assistant responses through Anthropic's Claude API."""

    # Reasoning counts toward max_tokens, so this leaves room for it; short replies stay short.
    __MAX_TOKENS = 16000
    __EFFORT = "low"
    __DEFAULT_TIMEOUT_SECONDS = 60

    def __init__(self, client=None, model_name=None, timeout_seconds=None, max_retries=None):
        """Set up the client; pass a shorter timeout or fewer retries for quick side calls."""
        self.__model_name = model_name or settings.ANTHROPIC_MODEL
        if not self.__model_name:
            raise self.__configuration_error("ANTHROPIC_MODEL is not configured.")
        self.__timeout_seconds = timeout_seconds or self.__DEFAULT_TIMEOUT_SECONDS
        self.__max_retries = max_retries
        self.__client = client or self.__create_client()

    def generate_response(self, system_prompt, messages):
        """Return Claude's text response for the supplied conversation."""
        try:
            response = self.__client.messages.create(
                model=self.__model_name,
                max_tokens=self.__MAX_TOKENS,
                output_config={"effort": self.__EFFORT},
                system=system_prompt,
                messages=messages,
            )
        except Exception as error:
            logger.exception("Claude response generation failed.")
            raise AIModelError("Claude could not generate a response.") from error
        return self.__extract_text(response)

    def __create_client(self):
        if not settings.ANTHROPIC_API_KEY:
            raise self.__configuration_error("ANTHROPIC_API_KEY is not configured.")
        try:
            from anthropic import Anthropic
        except ImportError as error:
            raise self.__configuration_error(
                "Install the anthropic package to use Claude."
            ) from error
        options = {"api_key": settings.ANTHROPIC_API_KEY, "timeout": self.__timeout_seconds}
        if self.__max_retries is not None:
            options["max_retries"] = self.__max_retries
        return Anthropic(**options)

    @staticmethod
    def __configuration_error(message):
        logger.error(message)
        return AIModelConfigurationError(message)

    @staticmethod
    def __extract_text(response):
        text = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        ).strip()
        if not text:
            raise AIModelError("Claude returned no text content.")
        return text