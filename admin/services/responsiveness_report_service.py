# Checks recorded chat timings and failures against the responsiveness requirement.
from dataclasses import dataclass
from datetime import date

from admin.services.diagnostics_service import DiagnosticsService
from admin.services.display_format import DisplayFormat
from admin.services.responsiveness_target import ResponsivenessTarget
from admin.services.time_window import TimeWindow


@dataclass(frozen=True)
class RequirementCheck:
    """One requirement, whether it was met, and sentences explaining the result."""

    title: str
    passed: bool
    result: str
    goal: str


@dataclass(frozen=True)
class ResponsivenessReport:
    """Everything the Performance page shows for one time window."""

    window: TimeWindow
    target: ResponsivenessTarget
    totals: dict
    daily: list
    checks: list

    @property
    def has_data(self):
        """Return whether any chat attempts were recorded in the window."""
        return self.totals["query_count"] > 0

    @property
    def meets_all(self):
        """Return whether every requirement check passed."""
        return all(check.passed for check in self.checks)

    @property
    def failure_percent(self):
        """Return the share of attempts that failed, as a percentage."""
        return DisplayFormat.share(self.totals["model_failure_count"], self.totals["query_count"])

    def chart_data(self):
        """Return the daily numbers the charts plot, in seconds."""
        return {
            "labels": [f"{row['day']:%b} {row['day'].day}" for row in self.daily],
            "average_seconds": [self.__in_seconds(row["average_total_ms"]) for row in self.daily],
            "p95_seconds": [self.__in_seconds(row["p95_total_ms"]) for row in self.daily],
            "target_seconds": self.target.response_ms / 1000,
            "answered": [row["completed_count"] for row in self.daily],
            "failed": [row["model_failure_count"] for row in self.daily],
        }

    @staticmethod
    def __in_seconds(milliseconds):
        return None if milliseconds is None else milliseconds / 1000


class ResponsivenessReportService:
    """Controller for the Performance page: diagnostics plus pass or fail per requirement."""

    def __init__(self, diagnostics=None, target=None):
        self.__diagnostics = diagnostics or DiagnosticsService()
        self.__target = target or ResponsivenessTarget.current()

    def report(self, window):
        """Return the responsiveness report for a day-based time window."""
        snapshot = self.__diagnostics.snapshot(window.days, self.__target.response_ms)
        totals = snapshot["totals"]
        return ResponsivenessReport(
            window=window,
            target=self.__target,
            totals=totals,
            daily=[self.__daily_row(point) for point in snapshot["series"]],
            checks=[self.__speed_check(totals), self.__reliability_check(totals)],
        )

    @staticmethod
    def __daily_row(point):
        return {**point, "day": date.fromisoformat(point["date"])}

    def __speed_check(self, totals):
        within, answered = totals["within_target_count"], totals["completed_count"]
        share = self.__rounded_share(within, answered)
        limit = DisplayFormat.seconds(self.__target.response_ms)
        return RequirementCheck(
            title="Response time",
            passed=share is not None and share >= self.__target.response_percent,
            result=self.__speed_result(share, within, answered, limit),
            goal=f"Goal: at least {DisplayFormat.percent(self.__target.response_percent)} "
            f"of answers within {limit}.",
        )

    @staticmethod
    def __speed_result(share, within, answered, limit):
        if share is None:
            return "No answers were completed in this range."
        return (
            f"{DisplayFormat.percent(share)} of answers ({within} of {answered}) "
            f"arrived within {limit}."
        )

    def __reliability_check(self, totals):
        failed, attempts = totals["model_failure_count"], totals["query_count"]
        share = self.__rounded_share(failed, attempts)
        attempt_word = "attempt" if attempts == 1 else "attempts"
        return RequirementCheck(
            title="Failure rate",
            passed=share is not None and share <= self.__target.max_failure_percent,
            result=f"{failed} of {attempts} {attempt_word} failed ({DisplayFormat.percent(share)}).",
            goal=f"Goal: no more than {DisplayFormat.percent(self.__target.max_failure_percent)} "
            "of attempts fail.",
        )

    @staticmethod
    def __rounded_share(part, whole):
        # Rounded to the one decimal shown on the page so the verdict matches the number.
        share = DisplayFormat.share(part, whole)
        return None if share is None else round(share, 1)
