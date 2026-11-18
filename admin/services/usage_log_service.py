# Summarizes answered chatbot queries for the administrator usage log.
from dataclasses import dataclass
from datetime import datetime

from django.contrib.auth import get_user_model
from django.db.models import Avg, Count, Max, Min, Q

from admin.services.time_window import TimeWindow
from chatbot.models import Chat, ChatMessage, QueryDiagnostic


@dataclass(frozen=True)
class UsageOverview:
    """Totals across every answered query in the chosen time range."""

    query_count: int
    account_count: int
    conversation_count: int
    guest_query_count: int
    average_response_ms: float | None
    slowest_response_ms: int | None
    without_documents_count: int
    failed_count: int


@dataclass(frozen=True)
class AccountUsage:
    """Totals for one account's answered queries; all guests share one entry."""

    name: str
    is_guest: bool
    query_count: int
    conversation_count: int
    average_response_ms: float | None
    slowest_response_ms: int | None
    first_active: datetime
    last_active: datetime


@dataclass(frozen=True)
class UsageLog:
    """Everything the usage log page shows: totals, per-account rows, and recent queries."""

    window: TimeWindow
    overview: UsageOverview
    accounts: list
    recent_queries: list

    @property
    def is_empty(self):
        """Return whether no queries were answered or attempted in the time range."""
        return self.overview.query_count == 0 and self.overview.failed_count == 0

    @property
    def is_recent_partial(self):
        """Return whether older queries were left out of the recent list."""
        return len(self.recent_queries) < self.overview.query_count


class UsageLogService:
    """Build the usage log from answered chatbot queries."""

    RECENT_LIMIT = 200

    def usage_log(self, window):
        """Return the totals, per-account usage, and newest queries inside a time window."""
        replies = self.__replies(window)
        return UsageLog(
            window=window,
            overview=self.__overview(replies, window),
            accounts=self.__accounts(replies),
            recent_queries=list(self.queries(window)[: self.RECENT_LIMIT]),
        )

    def queries(self, window):
        """Return every answered query in the window, newest first, with its cited source count."""
        return (
            self.__replies(window)
            .select_related("chat__user")
            .annotate(citation_count=Count("citations"))
            .order_by("-created_at", "-id")
        )

    @staticmethod
    def __replies(window):
        replies = ChatMessage.objects.filter(role=ChatMessage.Role.ASSISTANT)
        since = window.since()
        return replies if since is None else replies.filter(created_at__gte=since)

    def __overview(self, replies, window):
        totals = replies.aggregate(
            query_count=Count("id"),
            account_count=Count("chat__user", distinct=True),
            guest_query_count=Count("id", filter=Q(chat__user__isnull=True)),
            without_documents_count=Count("id", filter=Q(sources_unavailable=True)),
            **self.__shared_totals(),
        )
        return UsageOverview(failed_count=self.__failed_count(window), **totals)

    def __accounts(self, replies):
        rows = (
            replies.values(self.__username_lookup())
            .annotate(
                query_count=Count("id"),
                first_active=Min("created_at"),
                last_active=Max("created_at"),
                **self.__shared_totals(),
            )
            .order_by("-last_active")
        )
        return [self.__account_usage(row) for row in rows]

    def __account_usage(self, row):
        username = row.pop(self.__username_lookup())
        return AccountUsage(name=username or Chat.GUEST_NAME, is_guest=username is None, **row)

    @staticmethod
    def __shared_totals():
        return {
            "conversation_count": Count("chat", distinct=True),
            "average_response_ms": Avg("response_time_ms"),
            "slowest_response_ms": Max("response_time_ms"),
        }

    @staticmethod
    def __failed_count(window):
        failures = QueryDiagnostic.objects.filter(outcome=QueryDiagnostic.Outcome.MODEL_FAILED)
        since = window.since()
        return failures.count() if since is None else failures.filter(started_at__gte=since).count()

    @staticmethod
    def __username_lookup():
        return f"chat__user__{get_user_model().USERNAME_FIELD}"
