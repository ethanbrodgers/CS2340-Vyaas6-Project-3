# Measures how long each stage of producing a chat reply takes.
import time
from contextlib import contextmanager


class ReplyTimer:
    """Track elapsed milliseconds per stage, keeping a stage's time even when it fails."""

    RETRIEVAL = "retrieval"
    GENERATION = "generation"

    def __init__(self):
        self.__started = time.perf_counter()
        self.__durations = {}

    @contextmanager
    def timing(self, stage):
        """Record how long the wrapped block takes under the stage name."""
        started = time.perf_counter()
        try:
            yield
        finally:
            self.__durations[stage] = self.__milliseconds_since(started)

    def milliseconds(self, stage):
        """Return the recorded time for a stage, or 0 if it has not run."""
        return self.__durations.get(stage, 0)

    @property
    def total_ms(self):
        """Milliseconds since the timer was created."""
        return self.__milliseconds_since(self.__started)

    @staticmethod
    def __milliseconds_since(started):
        return round((time.perf_counter() - started) * 1000)
