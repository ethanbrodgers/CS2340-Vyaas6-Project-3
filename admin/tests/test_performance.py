# Verifies the responsiveness report, the editable target, and the Performance page routes.
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from admin.models import ResponseTimeTarget
from admin.services.display_format import DisplayFormat
from admin.services.responsiveness_report_service import ResponsivenessReportService
from admin.services.responsiveness_target import ResponsivenessTarget
from admin.services.time_window import PerformanceWindows
from chatbot.models import QueryDiagnostic

SUCCEEDED = QueryDiagnostic.Outcome.SUCCEEDED
FAILED = QueryDiagnostic.Outcome.MODEL_FAILED
TODAY = PerformanceWindows.from_key("1")


def record_attempt(total_ms, outcome=SUCCEEDED):
    """Save one diagnostic row started now."""
    QueryDiagnostic.objects.create(
        started_at=timezone.now(),
        retrieval_ms=10,
        generation_ms=10,
        total_ms=None if outcome == FAILED else total_ms,
        outcome=outcome,
    )


class ResponsivenessReportTests(TestCase):
    def setUp(self):
        self.target = ResponsivenessTarget(
            response_ms=1000, response_percent=75, max_failure_percent=20
        )

    def test_requirements_pass_when_exactly_at_the_limits(self):
        for total in (500, 900, 1000, 3000):
            record_attempt(total)
        record_attempt(None, FAILED)

        report = ResponsivenessReportService(target=self.target).report(TODAY)
        speed, reliability = report.checks

        self.assertTrue(speed.passed)
        self.assertIn("75% of answers (3 of 4) arrived within 1.0 s.", speed.result)
        self.assertTrue(reliability.passed)
        self.assertIn("1 of 5 attempts failed (20%).", reliability.result)
        self.assertTrue(report.meets_all)

    def test_requirements_fail_just_past_the_limits(self):
        for total in (500, 1001, 3000):
            record_attempt(total)
        record_attempt(None, FAILED)

        report = ResponsivenessReportService(target=self.target).report(TODAY)

        self.assertFalse(report.checks[0].passed)
        self.assertFalse(report.checks[1].passed)
        self.assertFalse(report.meets_all)

    def test_only_failures_means_speed_cannot_pass(self):
        record_attempt(None, FAILED)

        speed = ResponsivenessReportService(target=self.target).report(TODAY).checks[0]

        self.assertFalse(speed.passed)
        self.assertEqual(speed.result, "No answers were completed in this range.")

    def test_no_attempts_has_no_data(self):
        report = ResponsivenessReportService(target=self.target).report(TODAY)

        self.assertFalse(report.has_data)

    def test_chart_data_is_in_seconds_with_the_target(self):
        record_attempt(2500)
        record_attempt(None, FAILED)

        data = ResponsivenessReportService(target=self.target).report(TODAY).chart_data()

        self.assertEqual(data["average_seconds"], [2.5])
        self.assertEqual(data["p95_seconds"], [2.5])
        self.assertEqual(data["target_seconds"], 1.0)
        self.assertEqual(data["answered"], [1])
        self.assertEqual(data["failed"], [1])


class ResponsivenessTargetTests(TestCase):
    @override_settings(CHATBOT_RESPONSE_TARGET_MS=8000)
    def test_settings_are_used_until_an_administrator_saves_a_target(self):
        self.assertEqual(ResponsivenessTarget.current().response_ms, 8000)

        ResponseTimeTarget.save_ms(4500, None)
        ResponseTimeTarget.save_ms(6000, None)

        self.assertEqual(ResponsivenessTarget.current().response_ms, 6000)
        self.assertEqual(ResponseTimeTarget.objects.count(), 1)

    @override_settings(CHATBOT_MAX_FAILURE_PERCENT=150)
    def test_out_of_range_settings_are_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            ResponsivenessTarget.current()


class DisplayFormatTests(SimpleTestCase):
    def test_percent_drops_trailing_zero(self):
        self.assertEqual(DisplayFormat.percent(95.0), "95%")
        self.assertEqual(DisplayFormat.percent(96.54), "96.5%")
        self.assertEqual(DisplayFormat.percent(None), "Not recorded")

    def test_share_of_zero_is_none(self):
        self.assertIsNone(DisplayFormat.share(0, 0))
        self.assertEqual(DisplayFormat.share(1, 4), 25)


class PerformancePageTests(TestCase):
    def setUp(self):
        self.admin = self.__create_user("perf-admin", UserProfile.ADMINISTRATOR)
        self.client.force_login(self.admin)

    def test_page_shows_requirement_check_stats_and_chart_data(self):
        record_attempt(1200)

        response = self.client.get(reverse("admin_tools:performance"), {"days": "30"})

        self.assertContains(response, "Response time:")
        self.assertContains(response, "Met</span>", count=2)
        self.assertContains(response, 'id="performance-chart-data"')
        self.assertContains(response, 'href="?days=30" aria-current="page"')

    def test_empty_range_shows_empty_state_without_charts(self):
        response = self.client.get(reverse("admin_tools:performance_summary"), {"days": "1"})

        self.assertContains(response, "No chat attempts were recorded today.")
        self.assertNotContains(response, "performance-chart-data")

    def test_all_time_range_includes_old_attempts(self):
        record_attempt(1200)
        QueryDiagnostic.objects.update(started_at=timezone.now() - timedelta(days=90))

        response = self.client.get(reverse("admin_tools:performance"), {"days": "all"})

        self.assertContains(response, 'href="?days=all" aria-current="page"')
        self.assertContains(response, "of answers (1 of 1)")
        self.assertEqual(response.context["report"].totals["query_count"], 1)

    def test_empty_all_time_range_shows_empty_state(self):
        response = self.client.get(reverse("admin_tools:performance_summary"), {"days": "all"})

        self.assertContains(response, "No chat attempts have been recorded yet.")

    def test_invalid_day_range_is_rejected(self):
        for days in ("abc", "0", "365"):
            with self.subTest(days=days):
                response = self.client.get(reverse("admin_tools:performance_summary"), {"days": days})
                self.assertEqual(response.status_code, 400)

    def test_administrator_saves_target_in_seconds(self):
        response = self.client.post(
            reverse("admin_tools:performance_target") + "?days=30", {"response_seconds": "7.5"}
        )

        self.assertRedirects(
            response, reverse("admin_tools:performance") + "?days=30", fetch_redirect_response=False
        )
        saved = ResponseTimeTarget.objects.get()
        self.assertEqual(saved.response_ms, 7500)
        self.assertEqual(saved.updated_by, self.admin)
        self.assertContains(self.client.get(response["Location"]), "Response time target set to 7.5 s.")

    def test_invalid_target_shows_error_and_keeps_old_target(self):
        for value, message in (("0", "at least 0.5 seconds"), ("abc", "number of seconds")):
            with self.subTest(value=value):
                response = self.client.post(
                    reverse("admin_tools:performance_target"), {"response_seconds": value}
                )
                self.assertContains(response, message, status_code=400)
        self.assertFalse(ResponseTimeTarget.objects.exists())

    def test_non_administrators_cannot_view_or_change_performance(self):
        self.client.force_login(self.__create_user("perf-dev", UserProfile.DEVELOPER))

        self.assertEqual(self.client.get(reverse("admin_tools:performance_summary")).status_code, 403)
        response = self.client.post(reverse("admin_tools:performance_target"), {"response_seconds": "5"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(ResponseTimeTarget.objects.exists())

    @staticmethod
    def __create_user(username, role):
        user = get_user_model().objects.create_user(username=username, password="pw")
        UserProfile.objects.create(user=user, role=role)
        return user
