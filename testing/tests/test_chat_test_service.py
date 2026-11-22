# Verifies validation and storage of the shared chatbot tests.
from django.test import TestCase

from accounts.models import UserProfile
from testing.errors import ChatTestNotFoundError, ChatTestValidationError
from testing.models import ChatTest
from testing.services.chat_test_service import ChatTestService
from testing.tests.support import create_user, save_chat_test

VALID = {"name": "Deadline", "question": "When is the deadline?", "ideal_answer": "60 days."}


class ChatTestServiceTests(TestCase):
    def test_creates_trimmed_test_credited_to_author(self):
        author = create_user("author", UserProfile.DEVELOPER)

        test = ChatTestService().create({**VALID, "name": "  Deadline  "}, author)

        self.assertEqual(test.name, "Deadline")
        self.assertEqual(test.created_by, author)

    def test_rejects_missing_blank_or_non_text_fields(self):
        for field in ("name", "question", "ideal_answer"):
            for bad_value in (None, "   ", 5):
                payload = {**VALID, field: bad_value}
                if bad_value is None:
                    del payload[field]
                with self.assertRaises(ChatTestValidationError, msg=(field, bad_value)):
                    ChatTestService().create(payload, None)
        self.assertEqual(ChatTest.objects.count(), 0)

    def test_rejects_question_longer_than_a_chat_message(self):
        with self.assertRaises(ChatTestValidationError) as context:
            ChatTestService().create({**VALID, "question": "a" * 4001}, None)

        self.assertIn("4000 character limit", str(context.exception))

    def test_updates_and_deletes_a_test(self):
        test = save_chat_test("Old")

        ChatTestService().update(test.pk, {**VALID, "name": "New"})
        self.assertEqual(ChatTest.objects.get(pk=test.pk).name, "New")

        ChatTestService().delete(test.pk)
        self.assertFalse(ChatTest.objects.exists())

    def test_missing_test_raises_not_found(self):
        with self.assertRaises(ChatTestNotFoundError):
            ChatTestService().update(999, VALID)
        with self.assertRaises(ChatTestNotFoundError):
            ChatTestService().delete(999)

    def test_tests_to_run_defaults_to_all_in_name_order(self):
        second, first = save_chat_test("B"), save_chat_test("A")

        self.assertEqual(ChatTestService().tests_to_run({}), [first, second])

    def test_tests_to_run_keeps_requested_order_without_repeats(self):
        first, second = save_chat_test("A"), save_chat_test("B")

        chosen = ChatTestService().tests_to_run({"test_ids": [second.pk, first.pk, second.pk]})

        self.assertEqual(chosen, [second, first])

    def test_tests_to_run_rejects_bad_ids_and_reports_missing_ones(self):
        test = save_chat_test("A")
        for bad_ids in ([], "1", [0], [True], ["1"]):
            with self.assertRaises(ChatTestValidationError, msg=bad_ids):
                ChatTestService().tests_to_run({"test_ids": bad_ids})

        with self.assertRaises(ChatTestNotFoundError) as context:
            ChatTestService().tests_to_run({"test_ids": [test.pk, 999]})
        self.assertIn("999", str(context.exception))

    def test_tests_are_kept_when_author_is_deleted(self):
        author = create_user("author", UserProfile.DEVELOPER)
        test = ChatTestService().create(VALID, author)

        author.delete()

        self.assertIsNone(ChatTest.objects.get(pk=test.pk).created_by)

    def test_lists_each_tests_author_and_unknown_for_deleted_accounts(self):
        kept = create_user("kept", UserProfile.DEVELOPER)
        removed = create_user("removed", UserProfile.DEVELOPER)
        ChatTestService().create({**VALID, "name": "A"}, kept)
        ChatTestService().create({**VALID, "name": "B"}, removed)
        removed.delete()

        listed = ChatTestService().list_tests()

        self.assertEqual([test["created_by"] for test in listed], ["kept", ChatTest.UNKNOWN_AUTHOR])
