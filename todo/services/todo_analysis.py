# Holds the validated result of reading one chat turn for todo changes.
from dataclasses import dataclass


@dataclass(frozen=True)
class TodoAnalysis:
    """New lists as {"title", "items": [{"name", "priority"}]} and zero-based finished task indexes."""

    lists: list
    completed: list

    @classmethod
    def empty(cls):
        """Return an analysis with no new lists and no finished tasks."""
        return cls([], [])
