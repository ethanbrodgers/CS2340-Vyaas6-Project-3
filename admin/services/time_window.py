# Named time windows the admin pages let an administrator choose between.
from dataclasses import dataclass
from datetime import timedelta

from django.utils import timezone


class InvalidTimeWindowError(ValueError):
    """Raised when a requested range key is not one of the offered choices."""


@dataclass(frozen=True)
class TimeWindow:
    """One choice in a range picker, such as the last 7 days."""

    key: str
    label: str
    length: timedelta | None

    def since(self):
        """Return the earliest time inside the window, or None when it covers all time."""
        if self.length is None:
            return None
        return timezone.now() - self.length

    @property
    def days(self):
        """Return the window's length in whole days, or None when it covers all time."""
        if self.length is None:
            return None
        return self.length.days


class WindowChoices:
    """A fixed set of time windows; subclasses list the choices and the default key."""

    CHOICES = ()
    DEFAULT_KEY = ""

    @classmethod
    def from_key(cls, key):
        """Return the window for a range key, using the default when the key is missing."""
        wanted = key or cls.DEFAULT_KEY
        for window in cls.CHOICES:
            if window.key == wanted:
                return window
        raise InvalidTimeWindowError(f"Unknown time range '{wanted}'.")


class UsageWindows(WindowChoices):
    """The time ranges offered on the usage log."""

    CHOICES = (
        TimeWindow("24h", "Last 24 hours", timedelta(hours=24)),
        TimeWindow("7d", "Last 7 days", timedelta(days=7)),
        TimeWindow("30d", "Last 30 days", timedelta(days=30)),
        TimeWindow("all", "All time", None),
    )
    DEFAULT_KEY = "all"


class PerformanceWindows(WindowChoices):
    """The ranges offered on the Performance page, counted in whole UTC days."""

    CHOICES = (
        TimeWindow("1", "Today", timedelta(days=1)),
        TimeWindow("7", "Last 7 days", timedelta(days=7)),
        TimeWindow("30", "Last 30 days", timedelta(days=30)),
        TimeWindow("all", "All time", None),
    )
    DEFAULT_KEY = "7"
