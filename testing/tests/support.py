# Shared fakes and builders for Testing app tests.
import numpy as np
from django.contrib.auth import get_user_model

from accounts.models import UserProfile
from chatbot.services.question_type import QuestionType
from chatbot.services.reply_generator import GeneratedReply
from chatbot.services.reply_timer import ReplyTimer
from chatbot.services.source_set import SourceSet
from proj3.interfaces.embedder_interface import EmbedderInterface
from testing.models import ChatTest


class KeywordEmbedder(EmbedderInterface):
    """Point texts that mention the keyword one way and every other text another way."""

    def __init__(self, keyword):
        self.keyword = keyword
        self.calls = []

    def embed(self, texts):
        self.calls.append(list(texts))
        return np.array(
            [[1.0, 0.0] if self.keyword in text.lower() else [0.0, 1.0] for text in texts]
        )


class FakeReplyGenerator:
    """Answer each question from a dict; an Exception value is raised instead."""

    def __init__(self, answers, before_answer=None):
        self.answers = answers
        self.before_answer = before_answer
        self.calls = []

    def generate(self, message, history, user, timer=None):
        self.calls.append((message, history, user))
        if self.before_answer:
            self.before_answer()
        answer = self.answers[message]
        if isinstance(answer, Exception):
            raise answer
        return GeneratedReply(answer, [], SourceSet([]), QuestionType.FACTUAL, ReplyTimer())


def create_user(username, role):
    """Create a user with the given account role."""
    user = get_user_model().objects.create_user(username=username, password="RelocationHelp2026!")
    UserProfile.objects.create(user=user, role=role)
    return user


def save_chat_test(name, question="When is the deadline?", ideal_answer="Apply within 60 days."):
    """Save a stored chatbot test."""
    return ChatTest.objects.create(name=name, question=question, ideal_answer=ideal_answer)
