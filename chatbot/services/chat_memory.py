# Extracts durable user facts from one chat turn and stores them for retrieval.
import json

from chatbot.errors import ChatMemoryError
from documents.models import MemoryDocument
from documents.services.vector_db import VectorDB
from proj3.services.claude_ai_model import ClaudeAIModel


class ChatMemory:
    """Save new facts about a user's disaster and relocation situation."""

    @classmethod
    def extract_memory(
        cls, user, user_message, assistant_message, ai_model=None, embedder=None
    ):
        """Save new disaster and relocation facts from one chat turn."""
        current = cls.__current_documents(user)
        response = cls.__request_memory(
            current, user_message, assistant_message, ai_model
        )
        cls.__store_memory(user, cls.__parse_documents(response), embedder)

    @staticmethod
    def __current_documents(user):
        return list(MemoryDocument.objects.filter(user=user).order_by("id"))

    @classmethod
    def __request_memory(cls, documents, user_message, assistant_message, ai_model):
        model = ai_model or ClaudeAIModel()
        return model.generate_response(
            cls.__system_prompt(documents),
            [
                {
                    "role": "user",
                    "content": cls.__turn_message(user_message, assistant_message),
                }
            ],
        )

    @classmethod
    def __system_prompt(cls, documents):
        return f"""
        You update a user's saved memory from a single chat turn.
        Save only facts that help understand that user's own situation involving natural disasters and relocation.
        Ignore small talk, general knowledge, and advice the assistant suggested but the user did not state or confirm.
        Include a fact only when it is not already expressed in the current memory documents.
        Phrase each document as succinctly as possible.
        Phrase each document such that it could be understood later out of context. Documents should not make unexplained references to the given chat context.
        Always refer to the user as "the user." Every memory document should contain that phrase.
        Return a JSON object and nothing else, with no markdown, following the schema: 
            {'{"documents": [{"title": "short name", "text": "one succinct fact"}]}'}.
        Use an empty documents list when this turn adds no new fact.

        Current memory documents:
            {"".join([f"title: {document.title}\ntext: {document.text}\n" for document in documents])}
        """

    @staticmethod
    def __turn_message(user_message, assistant_message):
        return f"User message:\n{user_message}\n\nAssistant message:\n{assistant_message}"

    @classmethod
    def __parse_documents(cls, response):
        payload = cls.__load_payload(response)
        documents = payload.get("documents") if isinstance(payload, dict) else None
        if not isinstance(documents, list):
            raise ChatMemoryError(
                "Memory response must be a JSON object with a documents list."
            )
        return [cls.__valid_document(item) for item in documents]

    @classmethod
    def __load_payload(cls, response):
        if not isinstance(response, str) or not response.strip():
            raise ChatMemoryError("Memory response must be JSON text.")
        try:
            return json.loads(cls.__strip_fence(response))
        except json.JSONDecodeError as error:
            raise ChatMemoryError("Memory response was not valid JSON.") from error

    @staticmethod
    def __strip_fence(response):
        text = response.strip()
        if not text.startswith("```"):
            return text
        lines = text.splitlines()[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        return "\n".join(lines).strip()

    @classmethod
    def __valid_document(cls, item):
        title, text = cls.__title_and_text(item)
        if len(title) > 255:
            raise ChatMemoryError("A memory document title is too long.")
        return {"title": title, "text": text}

    @staticmethod
    def __title_and_text(item):
        if not isinstance(item, dict):
            raise ChatMemoryError("Each memory document must be a JSON object.")
        title = item.get("title")
        text = item.get("text")
        if not isinstance(title, str) or not isinstance(text, str):
            raise ChatMemoryError("Each memory document needs a title and text.")
        title = title.strip()
        text = text.strip()
        if not title or not text:
            raise ChatMemoryError("Each memory document needs a title and text.")
        return title, text

    @staticmethod
    def __store_memory(user, documents, embedder):
        for document in documents:
            saved = MemoryDocument.objects.create(
                user=user,
                title=document["title"],
                text=document["text"],
                citable=False,
            )
            VectorDB.ingest_document(saved, embedder=embedder)
