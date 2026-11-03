# Defines the shared contract for AI text-generation providers.
from abc import ABC, abstractmethod


class AIModelError(RuntimeError):
    """Raised when a language model cannot return a usable response."""


class AIModelConfigurationError(AIModelError):
    """Raised when required language model configuration is missing."""


class AIModelInterface(ABC):
    """Generate text responses from a system instruction and chat history."""

    @abstractmethod
    def generate_response(self, system_prompt: str, messages: list[dict[str, str]]) -> str:
        """Return an assistant response for the supplied conversation."""