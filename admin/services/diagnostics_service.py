# Builds anonymized daily summaries of chat attempts for the admin panel.
import math
from datetime import datetime, time, timedelta, timezone as dt_timezone

from django.utils import timezone

from chatbot.models import QueryDiagnostic


class DiagnosticsService:
    """Summarize chat attempts as totals and one point per day."""

    def snapshot(self, days, target_ms=None):
        """Return anonymized totals and one daily point per day in the window.

        When `days` is None, the window covers all time, starting on the first recorded day.
        When `target_ms` is given, totals also count answers that arrived within it.
        """
        day_count = self.__day_count(days)
        window_start = self.__window_start(day_count)
        attempts = self.__attempts_in_window(window_start, day_count)
        return {
            "days": day_count,
            "bucket": "day",
            "totals": self.__totals(attempts, target_ms),
            "series": self.__series(window_start, day_count, attempts),
        }

    def __day_count(self, days):
        if days is None:
            return self.__days_since_first_attempt()
        return self.__require_day_count(days)

    def __days_since_first_attempt(self):
        first = (
            QueryDiagnostic.objects.order_by("started_at")
            .values_list("started_at", flat=True)
            .first()
        )
        if first is None:
            return 1
        return max(1, (self.__today() - first.astimezone(dt_timezone.utc).date()).days + 1)

    def __require_day_count(self, days):
        if isinstance(days, bool) or not isinstance(days, int) or days < 1:
            raise ValueError("days must be a positive integer.")
        return days

    def __window_start(self, day_count):
        return self.__today() - timedelta(days=day_count - 1)

    @staticmethod
    def __today():
        return timezone.now().astimezone(dt_timezone.utc).date()

    def __attempts_in_window(self, window_start, day_count):
        start = self.__utc_midnight(window_start)
        end = self.__utc_midnight(window_start + timedelta(days=day_count))
        return list(QueryDiagnostic.objects.filter(started_at__gte=start, started_at__lt=end))

    def __series(self, window_start, day_count, attempts):
        grouped = self.__by_day(attempts)
        return [
            self.__day_point(day, grouped.get(day, ()))
            for day in self.__days(window_start, day_count)
        ]

    def __totals(self, attempts, target_ms):
        completed = self.__completed(attempts)
        return {
            **self.__counts(attempts),
            **self.__total_timings(completed),
            "average_retrieval_ms": self.__average(completed, "retrieval_ms"),
            "average_generation_ms": self.__average(completed, "generation_ms"),
            "max_total_ms": max(self.__total_values(completed), default=None),
            "within_target_count": self.__within_target_count(completed, target_ms),
        }

    def __day_point(self, day, attempts):
        return {
            "date": day.isoformat(),
            **self.__counts(attempts),
            **self.__total_timings(self.__completed(attempts)),
        }

    def __total_timings(self, completed):
        return {
            "completed_count": len(completed),
            "average_total_ms": self.__average(completed, "total_ms"),
            "p95_total_ms": self.__p95_total(completed),
        }

    def __within_target_count(self, completed, target_ms):
        if target_ms is None:
            return None
        return sum(value <= target_ms for value in self.__total_values(completed))

    def __counts(self, attempts):
        return {
            "query_count": len(attempts),
            "model_failure_count": self.__outcome_count(
                attempts, QueryDiagnostic.Outcome.MODEL_FAILED
            ),
            "retrieval_unavailable_count": self.__outcome_count(
                attempts, QueryDiagnostic.Outcome.RETRIEVAL_UNAVAILABLE
            ),
        }

    def __by_day(self, attempts):
        grouped = {}
        for attempt in attempts:
            day = attempt.started_at.astimezone(dt_timezone.utc).date()
            grouped.setdefault(day, []).append(attempt)
        return grouped

    def __days(self, window_start, day_count):
        return [window_start + timedelta(days=offset) for offset in range(day_count)]

    @staticmethod
    def __utc_midnight(day):
        return datetime.combine(day, time.min, tzinfo=dt_timezone.utc)

    @staticmethod
    def __completed(attempts):
        failed = QueryDiagnostic.Outcome.MODEL_FAILED
        return [attempt for attempt in attempts if attempt.outcome != failed]

    @staticmethod
    def __outcome_count(attempts, outcome):
        return sum(attempt.outcome == outcome for attempt in attempts)

    @staticmethod
    def __average(attempts, field_name):
        values = []
        for attempt in attempts:
            value = getattr(attempt, field_name)
            if value is not None:
                values.append(value)
        if not values:
            return None
        return round(sum(values) / len(values))

    @staticmethod
    def __total_values(attempts):
        return [attempt.total_ms for attempt in attempts if attempt.total_ms is not None]

    def __p95_total(self, attempts):
        values = sorted(self.__total_values(attempts))
        if not values:
            return None
        index = math.ceil(0.95 * len(values)) - 1
        return values[index]
