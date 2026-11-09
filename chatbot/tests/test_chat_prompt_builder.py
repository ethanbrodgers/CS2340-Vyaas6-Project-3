# Verifies the system prompt built for each kind of search result.
from django.test import SimpleTestCase

from chatbot.services.chat_prompt_builder import ChatPromptBuilder
from chatbot.services.source_set import SourceSet
from chatbot.tests.support import stub_fragment as fragment


class ChatPromptBuilderTests(SimpleTestCase):
    def test_includes_numbered_sources_and_background(self):
        source_set = SourceSet([fragment(4, "Shelter is open."), fragment(5, "Quiet", citable=False)])

        prompt = ChatPromptBuilder().build(source_set)

        self.assertIn('<source number="1">\nTitle: Doc 4\n\nShelter is open.\n</source>', prompt)
        self.assertIn("<background>\nQuiet\n</background>", prompt)
        self.assertIn("cite it right after that sentence", prompt)
        self.assertIn("facts the user shared in earlier conversations", prompt)

    def test_says_when_nothing_matched(self):
        prompt = ChatPromptBuilder().build(SourceSet([]))

        self.assertIn("No passages", prompt)
        self.assertNotIn("<source", prompt)

    def test_says_when_search_was_unavailable(self):
        prompt = ChatPromptBuilder().build(SourceSet.unavailable())

        self.assertIn("could not be searched", prompt)

    def test_always_starts_with_the_base_instructions(self):
        prompt = ChatPromptBuilder().build(SourceSet([]))

        self.assertTrue(prompt.startswith("You help people think through relocation"))
        self.assertIn("do not use Markdown", prompt)
        self.assertIn("Do not retract or second-guess an earlier answer", prompt)
