# Verifies that the tagged place list is always removed from a reply and its names are checked.
from django.test import SimpleTestCase

from chatbot.services.place_name_extractor import PlaceNameExtractor

ANSWER = "HUD can help with housing [1]."


class PlaceNameExtractorTests(SimpleTestCase):
    def test_well_formed_list(self):
        text = f'{ANSWER}\n<places>["HUD headquarters, Washington DC", "Asheville, NC"]</places>'

        self.assertEqual(
            self.__extract(text),
            (ANSWER, ["HUD headquarters, Washington DC", "Asheville, NC"]),
        )

    def test_missing_list_means_no_places(self):
        self.assertEqual(self.__extract(ANSWER), (ANSWER, []))

    def test_badly_formed_list_is_removed_and_logged(self):
        for body in ['["Asheville, NC"', '{"name": "Asheville"}', "Asheville, NC"]:
            with self.subTest(body=body):
                with self.assertLogs("chatbot.services.place_name_extractor", "WARNING"):
                    result = self.__extract(f"{ANSWER}\n<places>{body}</places>")
                self.assertEqual(result, (ANSWER, []))

    def test_cut_off_list_is_removed(self):
        with self.assertLogs("chatbot.services.place_name_extractor", "WARNING"):
            result = self.__extract(f'{ANSWER}\n<places>["Ashev')

        self.assertEqual(result, (ANSWER, []))

    def test_cut_off_list_that_still_parses_keeps_its_names(self):
        self.assertEqual(
            self.__extract(f'{ANSWER} <places>["Asheville, NC"]'),
            (ANSWER, ["Asheville, NC"]),
        )

    def test_duplicates_are_removed_without_regard_to_case(self):
        text = f'{ANSWER}<places>[" Asheville, NC ", "asheville, nc", "Raleigh, NC"]</places>'

        self.assertEqual(self.__extract(text)[1], ["Asheville, NC", "Raleigh, NC"])

    def test_blank_overlong_and_non_text_names_are_dropped(self):
        long_name = "x" * (PlaceNameExtractor.MAX_NAME_LENGTH + 1)
        text = f'{ANSWER}<places>["", "   ", 5, null, "{long_name}", "Raleigh, NC"]</places>'

        self.assertEqual(self.__extract(text)[1], ["Raleigh, NC"])

    def test_oversized_list_keeps_the_first_five_and_logs_the_rest(self):
        names = ", ".join(f'"Town {number}, NC"' for number in range(1, 8))

        with self.assertLogs("chatbot.services.place_name_extractor", "WARNING"):
            result = self.__extract(f"{ANSWER}<places>[{names}]</places>")

        self.assertEqual(result[1], [f"Town {number}, NC" for number in range(1, 6)])

    def test_text_after_the_list_is_kept(self):
        text = f'{ANSWER}\n<places>["Raleigh, NC"]</places>\nStay safe.'

        self.assertEqual(self.__extract(text), (f"{ANSWER}\n\nStay safe.", ["Raleigh, NC"]))

    @staticmethod
    def __extract(text):
        return PlaceNameExtractor().extract(text)
