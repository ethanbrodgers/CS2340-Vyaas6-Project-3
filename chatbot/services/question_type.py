# Lists the kinds of questions the chat can answer and how to answer each kind.
from django.db import models


class QuestionType(models.TextChoices):
    """A kind of user message, chosen before the reply is written."""

    GENERAL = "general", "General question"
    FACTUAL = "factual", "Factual lookup"
    EXPLANATION = "explanation", "Explanation"
    CREATIVE = "creative", "Creative response"

    @property
    def description(self):
        """Return the definition the decision layer uses to recognize this type."""
        return _DESCRIPTIONS[self.value]

    @property
    def instructions(self):
        """Return the response instructions added to the system prompt for this type."""
        return _INSTRUCTIONS[self.value]


_DESCRIPTIONS = {
    QuestionType.GENERAL: (
        "asks a general question or asks for help, such as how something works, "
        "what the user's options are, what to do next, or whether the assistant "
        "can help, without explicitly asking for detail"
    ),
    QuestionType.FACTUAL: (
        "asks for a specific fact, such as a deadline, amount, phone number, "
        "eligibility rule, address, or document name"
    ),
    QuestionType.EXPLANATION: (
        "explicitly asks for an explanation, more detail, or a description, "
        "with words like explain, go into detail, describe, elaborate, walk me "
        "through, or tell me more"
    ),
    QuestionType.CREATIVE: (
        "asks the assistant to write or reshape something, such as a letter, "
        "message, plan, checklist, script, or summary"
    ),
}

_OFFER_MORE_DETAIL = (
    "End with one short sentence offering to go into more detail. If the "
    "user's situation would change the answer, ask about it in that same "
    "sentence, for example: \"If you tell me whether you rent or own, I can go "
    "into more detail.\""
)

_INSTRUCTIONS = {
    QuestionType.GENERAL: (
        "This message is a general question. Answer in two to three sentences "
        "of plain text with no list, covering only the most important point or "
        "next step. " + _OFFER_MORE_DETAIL
    ),
    QuestionType.FACTUAL: (
        "This message asks for a specific fact. Answer in one to three "
        "sentences, leading with the fact itself. Cite the exact source for "
        "every fact. If the passages do not state the fact, say so instead of "
        "estimating it. " + _OFFER_MORE_DETAIL
    ),
    QuestionType.EXPLANATION: (
        "The user explicitly asked for an explanation or more detail, so give "
        "a fuller answer. Write short paragraphs in plain language, covering "
        "the reasons or steps in the order they happen. Use a short numbered "
        "list only for a sequence of steps, with one or two sentences per step. "
        "Point out anything the user should check or prepare."
    ),
    QuestionType.CREATIVE: (
        "This message asks you to write or reshape something, such as a "
        "letter, plan, or checklist. Produce the requested piece directly, "
        "ready for the user to use, with a sentence of context at most. Facts "
        "inside it, such as deadlines, amounts, and program names, must still "
        "come from the passages and be cited. Use placeholders like [your name] "
        "for details you do not know. Keep it short and readable."
    ),
}
