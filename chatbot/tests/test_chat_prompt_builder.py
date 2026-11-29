# Verifies the system prompt built for each kind of search result and question type.
from django.test import SimpleTestCase

from chatbot.services.chat_prompt_builder import ChatPromptBuilder
from chatbot.services.question_type import QuestionType
from chatbot.services.source_set import SourceSet
from chatbot.tests.support import stub_fragment as fragment
from settings.models import UserSettings


class ChatPromptBuilderTests(SimpleTestCase):
    def test_includes_numbered_sources_and_background(self):
        source_set = SourceSet([fragment(4, "Shelter is open."), fragment(5, "Quiet", memory=True)])

        prompt = self.__build(source_set)

        self.assertIn('<source number="1">\nTitle: Doc 4\n\nShelter is open.\n</source>', prompt)
        self.assertIn("<background>\nQuiet\n</background>", prompt)
        self.assertIn("cite it right after that sentence", prompt)
        self.assertIn("never claim the documents as a whole lack something", prompt)
        self.assertIn("facts the user shared in earlier conversations", prompt)

    def test_says_when_nothing_matched(self):
        prompt = self.__build(SourceSet([]))

        self.assertIn("No passages", prompt)
        self.assertNotIn("<source", prompt)

    def test_says_when_search_was_unavailable(self):
        prompt = self.__build(SourceSet.unavailable())

        self.assertIn("could not be searched", prompt)

    def test_always_starts_with_the_base_instructions(self):
        prompt = self.__build(SourceSet([]))

        self.assertTrue(prompt.startswith("You help people think through relocation"))
        self.assertIn("do not use Markdown", prompt)
        self.assertIn("Do not retract or second-guess an earlier answer", prompt)

    def test_standing_instructions_leave_length_to_the_caller(self):
        prompt = self.__build(SourceSet([]))

        self.assertNotIn("2-3 sentences", prompt)
        self.assertNotIn("write more only when the user explicitly asks", prompt)
        self.assertIn("within the length limit in these instructions", prompt)
        self.assertNotIn("genuinely needs it", prompt)
        self.assertNotIn("MAXIMUM", prompt)

    def test_unrelated_questions_restate_purpose_before_answering(self):
        prompt = self.__build(SourceSet([]))

        self.assertIn(
            "first say in one sentence that you are here to help with relocation "
            "after natural disasters, then answer within the length limit in these "
            "instructions",
            prompt,
        )

    def test_short_answers_offer_more_detail(self):
        for question_type in (QuestionType.GENERAL, QuestionType.FACTUAL):
            prompt = self.__build(SourceSet([]), question_type)

            self.assertIn("offering to go into more detail", prompt)

    def test_adds_only_the_chosen_question_types_instructions(self):
        for chosen in QuestionType:
            prompt = self.__build(SourceSet([]), chosen)

            self.assertIn(chosen.instructions, prompt)
            for other in QuestionType:
                if other != chosen:
                    self.assertNotIn(other.instructions, prompt)

    def test_question_type_instructions_come_before_the_sources(self):
        source_set = SourceSet([fragment(4, "Shelter is open.")])

        prompt = self.__build(source_set, QuestionType.FACTUAL)

        self.assertLess(
            prompt.index(QuestionType.FACTUAL.instructions), prompt.index("<source")
        )

    def test_every_question_type_ends_with_the_place_list_rules(self):
        for question_type in QuestionType:
            for source_set in (SourceSet([fragment(4, "Shelter is open.")]), SourceSet.unavailable()):
                prompt = self.__build(source_set, question_type)

                self.assertIn("<places>[", prompt)
                self.assertIn("Write nothing after the tag", prompt)
                self.assertGreater(prompt.index("<places>["), prompt.index(question_type.instructions))

    def test_includes_the_display_name_when_one_is_given(self):
        address = UserSettings(display_name="Ada").address_instruction()

        prompt = self.__build(SourceSet([]), address=address)

        self.assertIn('call them "Ada"', prompt)
        self.assertIn("That name is only what to call them.", prompt)

    def test_omits_the_name_line_when_there_is_no_account(self):
        prompt = self.__build(SourceSet([]), address="")

        self.assertNotIn("call them", prompt)
        self.assertIn("Write at most 10 sentences", prompt)

    def test_uses_each_response_length_cap(self):
        caps = {
            UserSettings.TO_THE_POINT: 6,
            UserSettings.AVERAGE: 10,
            UserSettings.DETAILED: 20,
        }

        for choice, cap in caps.items():
            prompt = self.__build(
                SourceSet([]),
                length=UserSettings.length_instruction_for(choice),
            )

            self.assertIn(f"Write at most {cap} sentences", prompt)
            self.assertIn("does not count toward that limit", prompt)
            for other in caps.values():
                if other != cap:
                    self.assertNotIn(f"Write at most {other} sentences", prompt)

    def test_place_list_rules_exclude_broad_places_and_user_addresses(self):
        prompt = self.__build(SourceSet([]))

        self.assertIn("Do not list states or countries", prompt)
        self.assertIn("any street address the user typed", prompt)
        self.assertIn("List at most 5 places", prompt)
        self.assertIn("never mention the tag, the list, or the map", prompt)

    @staticmethod
    def __build(source_set, question_type=QuestionType.GENERAL, address="", length=""):
        if not length:
            length = UserSettings.length_instruction_for(UserSettings.AVERAGE)
        return ChatPromptBuilder().build(source_set, question_type, address, length)
