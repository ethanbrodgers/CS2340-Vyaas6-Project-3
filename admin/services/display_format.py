# Formats durations and percentages for the admin pages.


class DisplayFormat:
    """Turn raw numbers into short, readable labels."""

    MISSING = "Not recorded"

    @classmethod
    def seconds(cls, milliseconds):
        """Format a duration in milliseconds as seconds with one decimal, such as 2.4 s."""
        if milliseconds is None:
            return cls.MISSING
        return f"{milliseconds / 1000:.1f} s"

    @classmethod
    def percent(cls, value):
        """Format a percentage with at most one decimal, such as 96.5% or 100%."""
        if value is None:
            return cls.MISSING
        text = f"{value:.1f}".removesuffix(".0")
        return f"{text}%"

    @staticmethod
    def share(part, whole):
        """Return part as a percentage of whole, or None when whole is zero."""
        if not whole:
            return None
        return part / whole * 100
