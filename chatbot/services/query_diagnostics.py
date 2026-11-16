# Saves one anonymized timing row for a chat attempt.
from chatbot.models import QueryDiagnostic


class QueryDiagnostics:
    """Record anonymized timing and outcome for one chat attempt."""

    def record(self, started_at, retrieval_ms, generation_ms, total_ms, outcome):
        """Save one diagnostic row with no user, conversation, or message text."""
        QueryDiagnostic.objects.create(
            started_at=started_at,
            retrieval_ms=retrieval_ms,
            generation_ms=generation_ms,
            total_ms=total_ms,
            outcome=outcome,
        )
