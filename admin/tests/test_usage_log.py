import csv
import io
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from admin.services.time_window import InvalidTimeWindowError, UsageWindows
from admin.services.usage_log_service import UsageLogService
from admin.templatetags.usage_format import seconds
from chatbot.models import Chat, ChatMessage, Citation, QueryDiagnostic

ALL_TIME = UsageWindows.from_key("all")


class UsageLogServiceTests(TestCase):
    def setUp(self):
        alice = get_user_model().objects.create_user(username="alice", password="pw")
        bob = get_user_model().objects.create_user(username="bob", password="pw")
        self.__answer(Chat.objects.create(user=alice), 1000)
        self.__answer(Chat.objects.create(user=alice), 3000)
        self.__answer(Chat.objects.create(session_key="guest"), None, sources_unavailable=True)
        self.__answer(Chat.objects.create(user=bob), 2000)

    def test_overview_totals_every_answered_query(self):
        overview = UsageLogService().usage_log(ALL_TIME).overview

        self.assertEqual(overview.query_count, 4)
        self.assertEqual(overview.account_count, 2)
        self.assertEqual(overview.guest_query_count, 1)
        self.assertEqual(overview.average_response_ms, 2000)
        self.assertEqual(overview.without_documents_count, 1)

    def test_accounts_are_grouped_with_most_recently_active_first(self):
        accounts = UsageLogService().usage_log(ALL_TIME).accounts

        self.assertEqual([account.name for account in accounts], ["bob", "Guest", "alice"])
        self.assertTrue(accounts[1].is_guest)
        self.assertEqual(accounts[2].query_count, 2)
        self.assertEqual(accounts[2].average_response_ms, 2000)
        self.assertIsNone(accounts[1].average_response_ms)

    def test_recent_queries_are_newest_first_and_limited(self):
        with mock.patch.object(UsageLogService, "RECENT_LIMIT", 2):
            usage_log = UsageLogService().usage_log(ALL_TIME)

        self.assertEqual([q.chat.owner_name() for q in usage_log.recent_queries], ["bob", "Guest"])
        self.assertTrue(usage_log.is_recent_partial)
        self.assertEqual(usage_log.overview.query_count, 4)

    @staticmethod
    def __answer(chat, response_time_ms, sources_unavailable=False):
        ChatMessage.objects.create(chat=chat, role="user", content="Help")
        ChatMessage.objects.create(
            chat=chat,
            role="assistant",
            content="Ok",
            response_time_ms=response_time_ms,
            sources_unavailable=sources_unavailable,
        )


class UsageLogPageTests(TestCase):
    def setUp(self):
        admin = get_user_model().objects.create_user(username="log-admin", password="pw")
        UserProfile.objects.create(user=admin, role=UserProfile.ADMINISTRATOR)
        self.client.force_login(admin)

    def test_empty_log_shows_empty_state(self):
        response = self.client.get(reverse("admin_tools:log"))

        self.assertContains(response, "No questions have been answered yet.")
        self.assertNotContains(response, "Recent activity")

    def test_answer_without_documents_is_flagged(self):
        chat = Chat.objects.create(session_key="guest")
        ChatMessage.objects.create(chat=chat, role="assistant", content="Ok", sources_unavailable=True)

        response = self.client.get(reverse("admin_tools:log_entries"))

        self.assertContains(response, "Unavailable</span>")
        self.assertContains(response, "Not recorded")


class SecondsFilterTests(SimpleTestCase):
    def test_formats_milliseconds_as_seconds(self):
        self.assertEqual(seconds(2449), "2.4 s")
        self.assertEqual(seconds(812.5), "0.8 s")

    def test_missing_duration_is_labeled(self):
        self.assertEqual(seconds(None), "Not recorded")


class UsageLogDetailTests(TestCase):
    def setUp(self):
        self.alice = get_user_model().objects.create_user(username="alice", password="pw")
        self.chat = Chat.objects.create(user=self.alice)

    def test_overview_counts_conversations_slowest_and_failures(self):
        self.__answer(self.chat, 1000)
        self.__answer(self.chat, 4000)
        self.__answer(Chat.objects.create(user=self.alice), 2000)
        self.__record_failure(timezone.now())

        usage_log = UsageLogService().usage_log(ALL_TIME)

        self.assertEqual(usage_log.overview.conversation_count, 2)
        self.assertEqual(usage_log.overview.slowest_response_ms, 4000)
        self.assertEqual(usage_log.overview.failed_count, 1)
        self.assertEqual(usage_log.accounts[0].conversation_count, 2)
        self.assertEqual(usage_log.accounts[0].slowest_response_ms, 4000)

    def test_time_range_leaves_out_older_queries_and_failures(self):
        old = self.__answer(self.chat, 1000)
        ChatMessage.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=3))
        self.__answer(self.chat, 2000)
        self.__record_failure(timezone.now() - timedelta(days=3))

        usage_log = UsageLogService().usage_log(UsageWindows.from_key("24h"))

        self.assertEqual(usage_log.overview.query_count, 1)
        self.assertEqual(usage_log.overview.failed_count, 0)
        self.assertEqual(UsageLogService().usage_log(ALL_TIME).overview.query_count, 2)

    def test_recent_queries_include_cited_source_count(self):
        reply = self.__answer(self.chat, 1000)
        Citation.objects.create(message=reply, number=1, title="Fact sheet")
        Citation.objects.create(message=reply, number=2, title="Appeals guide")

        query = UsageLogService().usage_log(ALL_TIME).recent_queries[0]

        self.assertEqual(query.citation_count, 2)

    def test_unknown_range_is_rejected(self):
        with self.assertRaises(InvalidTimeWindowError):
            UsageWindows.from_key("forever")

    @staticmethod
    def __answer(chat, response_time_ms):
        return ChatMessage.objects.create(
            chat=chat, role="assistant", content="Ok", response_time_ms=response_time_ms
        )

    @staticmethod
    def __record_failure(started_at):
        QueryDiagnostic.objects.create(
            started_at=started_at,
            retrieval_ms=5,
            generation_ms=5,
            outcome=QueryDiagnostic.Outcome.MODEL_FAILED,
        )


class UsageLogExportTests(TestCase):
    def setUp(self):
        admin = get_user_model().objects.create_user(username="export-admin", password="pw")
        UserProfile.objects.create(user=admin, role=UserProfile.ADMINISTRATOR)
        self.client.force_login(admin)

    def test_csv_has_a_row_per_answered_query(self):
        member = get_user_model().objects.create_user(username="alice", password="pw")
        ChatMessage.objects.create(
            chat=Chat.objects.create(user=member), role="assistant", content="Ok", response_time_ms=2449
        )

        response = self.client.get(reverse("admin_tools:log_export"), {"range": "7d"})

        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn('filename="usage-log-7d.csv"', response["Content-Disposition"])
        rows = list(csv.reader(io.StringIO(response.content.decode())))
        self.assertEqual(rows[0][1], "Account")
        self.assertEqual(rows[1][1:], ["alice", str(Chat.objects.get().pk), "2.45", "0", "Used"])
        self.assertEqual(len(rows), 2)

    def test_csv_cells_that_look_like_formulas_are_escaped(self):
        member = get_user_model().objects.create_user(username="=cmd", password="pw")
        ChatMessage.objects.create(chat=Chat.objects.create(user=member), role="assistant", content="Ok")

        response = self.client.get(reverse("admin_tools:log_export"))

        self.assertIn("'=cmd", response.content.decode())

    def test_export_rejects_unknown_range_and_non_administrators(self):
        self.assertEqual(
            self.client.get(reverse("admin_tools:log_export"), {"range": "forever"}).status_code, 400
        )
        developer = get_user_model().objects.create_user(username="export-dev", password="pw")
        UserProfile.objects.create(user=developer, role=UserProfile.DEVELOPER)
        self.client.force_login(developer)

        self.assertEqual(self.client.get(reverse("admin_tools:log_export")).status_code, 403)
