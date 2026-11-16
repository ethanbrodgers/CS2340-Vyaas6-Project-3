# Builds anonymized daily summaries of chat attempts for the admin panel.
import math
from datetime import datetime, time, timedelta, timezone as dt_timezone

from django.utils import timezone

from chatbot.models import QueryDiagnostic


class DiagnosticsService:
    """Summarize chat attempts as totals and one point per day."""

    def snapshot(self, days):
        """Return anonymized totals and one daily point per day in the window."""
        day_count = self.__require_day_count(days)
        window_start = self.__window_start(day_count)
        attempts = self.__attempts_in_window(window_start, day_count)
        return {
            "days": day_count,
            "bucket": "day",
            "totals": self.__totals(attempts),
            "series": self.__series(window_start, day_count, attempts),
        }

    def __require_day_count(self, days):
        if isinstance(days, bool) or not isinstance(days, int) or days < 1:
            raise ValueError("days must be a positive integer.")
        return days

    def __window_start(self, day_count):
        today = timezone.now().astimezone(dt_timezone.utc).date()
        return today - timedelta(days=day_count - 1)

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

    def __totals(self, attempts):
        completed = self.__completed(attempts)
        return {
            **self.__counts(attempts),
            "average_total_ms": self.__average(completed, "total_ms"),
            "average_retrieval_ms": self.__average(completed, "retrieval_ms"),
            "average_generation_ms": self.__average(completed, "generation_ms"),
            "p95_total_ms": self.__p95_total(completed),
        }

    def __day_point(self, day, attempts):
        return {
            "date": day.isoformat(),
            **self.__counts(attempts),
            "average_total_ms": self.__average(self.__completed(attempts), "total_ms"),
        }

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
    def __p95_total(attempts):
        '''returns the attempt at the 95th percentile in total_ms'''
        values = sorted(
            attempt.total_ms for attempt in attempts if attempt.total_ms is not None
        )
        if not values:
            return None
        index = math.ceil(0.95 * len(values)) - 1
        return values[index]
