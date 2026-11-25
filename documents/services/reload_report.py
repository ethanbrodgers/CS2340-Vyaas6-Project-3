from dataclasses import dataclass, field


@dataclass
class ReloadReport:
    """The outcome of reloading every web page document."""

    total: int
    reloaded: int = 0
    # One message per web page that could not be reloaded, saying why.
    failures: list[str] = field(default_factory=list)

    @property
    def has_failures(self):
        """Return True when at least one web page could not be reloaded."""
        return bool(self.failures)

    def summary(self):
        """Return one sentence describing the overall outcome."""
        if self.total == 0:
            return "There are no web page documents to reload."
        if not self.has_failures:
            return f"Reloaded all {self.__pages(self.total)}."
        return (
            f"Reloaded {self.reloaded} of {self.__pages(self.total)}. "
            f"{len(self.failures)} could not be reloaded and kept their existing text and passages."
        )

    @staticmethod
    def __pages(count):
        return f"{count} web page" if count == 1 else f"{count} web pages"
