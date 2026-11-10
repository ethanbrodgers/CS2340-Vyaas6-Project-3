# Summarizes chatbot queries per account for the administrator usage log.
from dataclasses import dataclass, field

from chatbot.models import ChatMessage


@dataclass
class UserUsage:
    """One account's answered queries, newest first."""

    name: str
    queries: list = field(default_factory=list)

    @property
    def query_count(self):
        """Return how many queries this account has sent."""
        return len(self.queries)


class UsageLogService:
    """Group answered chatbot queries by the account that sent them."""

    GUEST_NAME = "Guest"
    __RECENT_LIMIT = 500

    def summaries(self):
        """Return a UserUsage for each account, with the most recently active account first."""
        usage_by_name = {}
        for reply in self.__recent_replies():
            name = self.__sender_name(reply.chat)
            usage_by_name.setdefault(name, UserUsage(name)).queries.append(reply)
        return list(usage_by_name.values())

    def __recent_replies(self):
        return (
            ChatMessage.objects.filter(role=ChatMessage.Role.ASSISTANT)
            .select_related("chat__user")
            .order_by("-created_at", "-id")[: self.__RECENT_LIMIT]
        )

    def __sender_name(self, chat):
        return chat.user.get_username() if chat.user_id else self.GUEST_NAME
