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

    __MAX_TOKENS = 1024

    def __init__(self, client=None, model_name=None):
        self.__model_name = model_name or settings.ANTHROPIC_MODEL
        if not self.__model_name:
            raise AIModelConfigurationError("ANTHROPIC_MODEL is not configured.")
        self.__client = client or self.__create_client()

    def generate_response(self, system_prompt, messages):
        """Return Claude's text response for the supplied conversation."""
        try:
            response = self.__client.messages.create(
                model=self.__model_name,
                max_tokens=self.__MAX_TOKENS,
                system=system_prompt,
                messages=messages,
            )
        except Exception as error:
            logger.exception("Claude response generation failed.")
            raise AIModelError("Claude could not generate a response.") from error
        return self.__extract_text(response)

    def __create_client(self):
        if not settings.ANTHROPIC_API_KEY:
            raise AIModelConfigurationError("ANTHROPIC_API_KEY is not configured.")
        try:
            from anthropic import Anthropic
        except ImportError as error:
            raise AIModelConfigurationError(
                "Install the anthropic package to use Claude."
            ) from error
        return Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    @staticmethod
    def __extract_text(response):
        text = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        ).strip()
        if not text:
            raise AIModelError("Claude returned no text content.")
        return text