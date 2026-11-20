# Shared fakes and builders for chatbot tests.
from types import SimpleNamespace

from chatbot.interfaces.document_retriever_interface import (
    DocumentRetrievalError,
    DocumentRetrieverInterface,
)
from chatbot.services.chat_service import ChatService
from chatbot.services.question_classifier import QuestionClassifier
from chatbot.services.question_type import QuestionType
from documents.models import Fragment
from documents.tests.support import save_text_document
from map.services.chat_location_service import ChatLocationService
from proj3.interfaces.ai_model_interface import AIModelInterface


class FakeAIModel(AIModelInterface):
    """Return a fixed response and record every call."""

    def __init__(self, response="A practical response."):
        self.response = response
        self.calls = []

    def generate_response(self, system_prompt, messages):
        self.calls.append((system_prompt, messages))
        return self.response


class FakeRetriever(DocumentRetrieverInterface):
    """Return a fixed list of fragments and record every search."""

    def __init__(self, fragments=None):
        self.fragments = fragments or []
        self.calls = []

    def retrieve(self, prompt, user):
        self.calls.append((prompt, user))
        return list(self.fragments)


class FailingRetriever(DocumentRetrieverInterface):
    """Fail every search, as when the embedding model can't load."""

    def retrieve(self, prompt, user):
        raise DocumentRetrievalError("Document search failed.")


class RecordingClassifier(QuestionClassifier):
    """Classify with a fixed label and record each (message, previous message) pair."""

    def __init__(self, question_type=QuestionType.GENERAL):
        super().__init__(FakeAIModel(question_type.value))
        self.calls = []

    def classify(self, message, previous_message=None):
        self.calls.append((message, previous_message))
        return super().classify(message, previous_message)


def fixed_classifier(question_type=QuestionType.GENERAL):
    """Return a real classifier whose model always answers with this type's label."""
    return RecordingClassifier(question_type)


class RecordingLocationService(ChatLocationService):
    """Save pending locations as usual, but record lookups instead of running them."""

    def __init__(self):
        super().__init__()
        self.resolved_chat_ids = []

    def resolve_pending(self, chat_id):
        self.resolved_chat_ids.append(chat_id)


def make_chat_service(ai_model=None, retriever=None, **kwargs):
    """Return a ChatService that never calls the real model or starts a real location lookup."""
    kwargs.setdefault("classifier", fixed_classifier())
    kwargs.setdefault("location_service", RecordingLocationService())
    return ChatService(ai_model or FakeAIModel(), retriever, **kwargs)


def save_fragment(document, content):
    """Save a fragment for the document without running the embedder."""
    return Fragment.objects.create(document=document, content=content, vectorization=[1.0])


def save_document_with_fragments(title, *contents):
    """Save a text document and one fragment per content string."""
    document = save_text_document(title, " ".join(contents))
    return [save_fragment(document, content) for content in contents]


def stub_fragment(document_id, content, memory=False):
    """Return an unsaved stand-in for a fragment and its document."""
    document = SimpleNamespace(
        pk=document_id, title=f"Doc {document_id}", is_memory=lambda: memory
    )
    return SimpleNamespace(document_id=document_id, document=document, content=content)
