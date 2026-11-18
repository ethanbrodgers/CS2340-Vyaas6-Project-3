# Writes answered chatbot queries as a CSV file for spreadsheet use.
import csv


class UsageLogCsvExporter:
    """Write one CSV row per answered query."""

    HEADER = (
        "Time (UTC)",
        "Account",
        "Conversation",
        "Response time (s)",
        "Sources cited",
        "Reference documents",
    )
    # Spreadsheet apps run cells starting with these characters as formulas.
    FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

    def write(self, queries, output):
        """Write the header and one row per query to a writable text stream."""
        writer = csv.writer(output)
        writer.writerow(self.HEADER)
        for query in queries:
            writer.writerow([self.__safe_cell(cell) for cell in self.__row(query)])

    @staticmethod
    def __row(query):
        return (
            query.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            query.chat.owner_name(),
            query.chat_id,
            "" if query.response_time_ms is None else f"{query.response_time_ms / 1000:.2f}",
            query.citation_count,
            "Unavailable" if query.sources_unavailable else "Used",
        )

    def __safe_cell(self, value):
        text = str(value)
        return f"'{text}" if text.startswith(self.FORMULA_PREFIXES) else text
