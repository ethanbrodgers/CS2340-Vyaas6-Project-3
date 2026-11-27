# Verifies that chat turns become succinct memory documents.
import json

import numpy as np
from django.contrib.auth import get_user_model
from django.test import TestCase

from chatbot.errors import ChatMemoryError
from chatbot.services.chat_memory import ChatMemory
from documents.models import Fragment, MemoryDocument
from settings.models import UserSettings
from proj3.interfaces.ai_model_interface import AIModelInterface
from proj3.interfaces.embedder_interface import EmbedderInterface


class FixedEmbedder(EmbedderInterface):
    def embed(self, texts):
        return np.vstack([np.ones(4, dtype=np.float64) for _ in texts])


class ScriptedModel(AIModelInterface):
    def __init__(self, response):
        self.response = response
        self.calls = []

    def generate_response(self, system_prompt, messages):
        self.calls.append((system_prompt, messages))
        return self.response


class ChatMemoryTests(TestCase):
    def test_saves_new_facts_with_fragments(self):
        user = self.__user("owner")
        response = json.dumps(
            {
                "documents": [
                    {"title": "Houston flood", "text": "The user's Houston home flooded."},
                    {"title": "Household", "text": "The user has two children."},
                ]
            }
        )
        model = ScriptedModel(response)

        self.__extract(user, model, "My house in Houston flooded and I have two kids.")

        saved = list(MemoryDocument.objects.filter(user=user).order_by("id"))
        self.assertEqual([document.title for document in saved], ["Houston flood", "Household"])
        self.assertTrue(all(document.is_memory() for document in saved))
        self.assertEqual(Fragment.objects.filter(document__in=saved).count(), 2)
        prompt, messages = model.calls[0]
        self.assertIn("natural disasters", prompt)
        self.assertIn("relocation", prompt)
        self.assertIn("succinctly", prompt)
        self.assertIn('{"documents":', prompt)
        self.assertIn("My house in Houston flooded and I have two kids.", messages[0]["content"])
        self.assertIn("A practical response.", messages[0]["content"])

    def test_prompt_includes_only_this_users_memory(self):
        user = self.__user("owner")
        other = self.__user("other")
        MemoryDocument.objects.create(
            user=user,
            title="Houston flood",
            text="The user's Houston home flooded.",
        )
        MemoryDocument.objects.create(
            user=other,
            title="Secret plan",
            text="The other user is leaving Atlanta.",
        )
        model = ScriptedModel(json.dumps({"documents": []}))

        self.__extract(user, model, "The water is still in the house.")

        prompt = model.calls[0][0]
        self.assertIn("Houston flood", prompt)
        self.assertIn("The user's Houston home flooded.", prompt)
        self.assertNotIn("Secret plan", prompt)
        self.assertNotIn("Atlanta", prompt)
        self.assertEqual(MemoryDocument.objects.filter(user=user).count(), 1)

    def test_skips_saving_when_chat_memory_is_off(self):
        user = self.__user("owner")
        MemoryDocument.objects.create(
            user=user,
            title="Houston flood",
            text="The user's Houston home flooded.",
        )
        UserSettings.objects.create(
            user=user,
            display_name=user.username,
            chat_memory=False,
        )
        model = ScriptedModel(
            json.dumps({"documents": [{"title": "Pets", "text": "The user has a dog."}]})
        )

        self.__extract(user, model, "I have a dog.")

        self.assertEqual(model.calls, [])
        self.assertEqual(MemoryDocument.objects.get().title, "Houston flood")

    def test_empty_document_list_saves_nothing(self):
        user = self.__user("owner")
        model = ScriptedModel(json.dumps({"documents": []}))

        self.__extract(user, model, "Hello there.")

        self.assertEqual(MemoryDocument.objects.count(), 0)

    def test_fenced_json_is_saved(self):
        user = self.__user("owner")
        body = json.dumps(
            {"documents": [{"title": "Pets", "text": "The user has a dog."}]}
        )
        model = ScriptedModel(f"```json\n{body}\n```")

        self.__extract(user, model, "I have a dog and we have to relocate.")

        self.assertEqual(MemoryDocument.objects.get(user=user).title, "Pets")

    def test_invalid_response_saves_nothing(self):
        user = self.__user("owner")
        responses = [
            "not json",
            '{"documents": [{"title": "Ok", "text": "A real fact."}, "bad"]}',
            json.dumps({"documents": [{"title": "x" * 256, "text": "A real fact."}]}),
            json.dumps({"documents": [{"title": " ", "text": "A real fact."}]}),
        ]

        for response in responses:
            with self.subTest(response=response[:40]):
                with self.assertRaises(ChatMemoryError):
                    self.__extract(user, ScriptedModel(response), "My home flooded.")
                self.assertEqual(MemoryDocument.objects.count(), 0)

    def test_ingest_failure_keeps_the_saved_row(self):
        user = self.__user("owner")
        model = ScriptedModel(
            json.dumps(
                {"documents": [{"title": "Houston flood", "text": "The home flooded."}]}
            )
        )

        with self.assertRaises(RuntimeError):
            ChatMemory.extract_memory(
                user,
                "My home flooded.",
                "A practical response.",
                ai_model=model,
                embedder=BrokenEmbedder(),
            )

        document = MemoryDocument.objects.get()
        self.assertEqual(document.title, "Houston flood")
        self.assertEqual(document.fragments.count(), 0)

    def __extract(self, user, model, user_message):
        ChatMemory.extract_memory(
            user,
            user_message,
            "A practical response.",
            ai_model=model,
            embedder=FixedEmbedder(),
        )

    @staticmethod
    def __user(username):
        return get_user_model().objects.create_user(username=username, password="password")


class BrokenEmbedder(EmbedderInterface):
    def embed(self, texts):
        raise RuntimeError("embed failed")
