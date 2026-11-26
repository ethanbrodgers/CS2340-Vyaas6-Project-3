# Verifies anonymized diagnostic summaries for a caller-chosen day count.
from datetime import timedelta, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from admin.services.diagnostics_service import DiagnosticsService
from chatbot.models import QueryDiagnostic
from chatbot.tests.support import FakeAIModel, FakeRetriever, make_chat_service


class DiagnosticsServiceTests(TestCase):
    def test_snapshot_hides_message_text_and_username(self):
        user = get_user_model().objects.create_user(
            username="hidden-account", password="password"
        )
        phrase = "private shelter question"
        with patch("chatbot.services.chat_service.threading.Thread"):
            make_chat_service(FakeAIModel(), FakeRetriever()).send_message(phrase, user=user)

        snapshot = DiagnosticsService().snapshot(3)

        rendered = str(snapshot)
        self.assertNotIn(phrase, rendered)
        self.assertNotIn("hidden-account", rendered)
        self.assertEqual(snapshot["days"], 3)
        self.assertEqual(snapshot["bucket"], "day")
        self.assertEqual(snapshot["totals"]["query_count"], 1)
        self.assertIsNotNone(snapshot["totals"]["average_total_ms"])
        self.assertEqual(len(snapshot["series"]), 3)

    def test_series_length_matches_each_requested_day_count(self):
        self.assertEqual(len(DiagnosticsService().snapshot(1)["series"]), 1)
        self.assertEqual(len(DiagnosticsService().snapshot(6)["series"]), 6)

    def test_empty_days_are_zero_filled_and_old_rows_are_excluded(self):
        now = timezone.now()
        self.__record(now, 100, QueryDiagnostic.Outcome.SUCCEEDED)
        self.__record(now - timedelta(days=1), 300, QueryDiagnostic.Outcome.RETRIEVAL_UNAVAILABLE)
        self.__record(now - timedelta(days=10), 900, QueryDiagnostic.Outcome.SUCCEEDED)

        snapshot = DiagnosticsService().snapshot(4)
        series = snapshot["series"]
        today = now.astimezone(dt_timezone.utc).date()

        self.assertEqual([point["date"] for point in series], [
            (today - timedelta(days=3)).isoformat(),
            (today - timedelta(days=2)).isoformat(),
            (today - timedelta(days=1)).isoformat(),
            today.isoformat(),
        ])
        self.assertEqual(series[0]["query_count"], 0)
        self.assertIsNone(series[0]["average_total_ms"])
        self.assertEqual(series[2]["query_count"], 1)
        self.assertEqual(series[2]["retrieval_unavailable_count"], 1)
        self.assertEqual(series[2]["average_total_ms"], 300)
        self.assertEqual(series[3]["query_count"], 1)
        self.assertEqual(series[3]["average_total_ms"], 100)
        self.assertEqual(snapshot["totals"]["query_count"], 2)
        self.assertEqual(snapshot["totals"]["retrieval_unavailable_count"], 1)
        self.assertEqual(snapshot["totals"]["average_total_ms"], 200)

    def test_averages_and_percentile_ignore_model_failures(self):
        now = timezone.now()
        for total in (10, 20, 30, 40, 50):
            self.__record(now, total, QueryDiagnostic.Outcome.SUCCEEDED)
        self.__record(
            now,
            None,
            QueryDiagnostic.Outcome.MODEL_FAILED,
            retrieval_ms=15,
            generation_ms=25,
        )

        totals = DiagnosticsService().snapshot(2)["totals"]

        self.assertEqual(totals["query_count"], 6)
        self.assertEqual(totals["model_failure_count"], 1)
        self.assertEqual(totals["average_total_ms"], 30)
        self.assertEqual(totals["average_retrieval_ms"], 10)
        self.assertEqual(totals["average_generation_ms"], 10)
        self.assertEqual(totals["p95_total_ms"], 50)

    def test_target_count_slowest_and_daily_percentile(self):
        now = timezone.now()
        for total in (100, 200, 300):
            self.__record(now, total, QueryDiagnostic.Outcome.SUCCEEDED)
        self.__record(now, None, QueryDiagnostic.Outcome.MODEL_FAILED)

        snapshot = DiagnosticsService().snapshot(1, target_ms=200)

        self.assertEqual(snapshot["totals"]["within_target_count"], 2)
        self.assertEqual(snapshot["totals"]["completed_count"], 3)
        self.assertEqual(snapshot["totals"]["max_total_ms"], 300)
        self.assertEqual(snapshot["series"][0]["p95_total_ms"], 300)
        self.assertIsNone(DiagnosticsService().snapshot(1)["totals"]["within_target_count"])

    def test_all_time_starts_on_the_first_recorded_day(self):
        now = timezone.now()
        self.__record(now, 100, QueryDiagnostic.Outcome.SUCCEEDED)
        self.__record(now - timedelta(days=40), 900, QueryDiagnostic.Outcome.SUCCEEDED)

        snapshot = DiagnosticsService().snapshot(None)
        first_day = (now - timedelta(days=40)).astimezone(dt_timezone.utc).date()

        self.assertEqual(snapshot["days"], 41)
        self.assertEqual(snapshot["series"][0]["date"], first_day.isoformat())
        self.assertEqual(snapshot["totals"]["query_count"], 2)

    def test_all_time_without_attempts_covers_today_only(self):
        snapshot = DiagnosticsService().snapshot(None)

        self.assertEqual(snapshot["days"], 1)
        self.assertEqual(snapshot["totals"]["query_count"], 0)

    def test_non_positive_day_count_raises(self):
        for days in (0, -3, True, 2.5, "2"):
            with self.subTest(days=days):
                with self.assertRaises(ValueError):
                    DiagnosticsService().snapshot(days)
        self.assertEqual(QueryDiagnostic.objects.count(), 0)

    def __record(self, started_at, total_ms, outcome, retrieval_ms=10, generation_ms=10):
        stored_total = None if outcome == QueryDiagnostic.Outcome.MODEL_FAILED else total_ms
        QueryDiagnostic.objects.create(
            started_at=started_at,
            retrieval_ms=retrieval_ms,
            generation_ms=generation_ms,
            total_ms=stored_total,
            outcome=outcome,
        )
