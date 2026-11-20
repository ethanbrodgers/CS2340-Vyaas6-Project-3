# Separates the tagged list of place names from the end of an assistant reply.
import json
import logging
import re

logger = logging.getLogger(__name__)


class PlaceNameExtractor:
    """Remove the <places> list from a reply and return its checked place names."""

    MAX_PLACES = 5
    MAX_NAME_LENGTH = 120
    # A reply cut off mid-list has no closing tag, so the list runs to the end of the text.
    __TAG = re.compile(r"[ \t]*<places>(.*?)(?:</places>|\Z)", re.DOTALL | re.IGNORECASE)

    def extract(self, text):
        """Return the reply without any place list, and the list's names in order."""
        bodies = [match.group(1) for match in self.__TAG.finditer(text)]
        visible = self.__TAG.sub("", text).strip()
        names = [name for body in bodies for name in self.__parse(body)]
        return visible, self.__checked(names)

    @staticmethod
    def __parse(body):
        try:
            names = json.loads(body.strip())
        except json.JSONDecodeError:
            logger.warning("Ignoring a place list that is not valid JSON.")
            return []
        if not isinstance(names, list):
            logger.warning("Ignoring a place list that is not a JSON list.")
            return []
        return names

    def __checked(self, names):
        unique = {}
        for name in names:
            if isinstance(name, str) and 0 < len(name.strip()) <= self.MAX_NAME_LENGTH:
                unique.setdefault(name.strip().casefold(), name.strip())
        kept = list(unique.values())
        if len(kept) > self.MAX_PLACES:
            logger.warning(
                "Dropping %s place names past the limit of %s.",
                len(kept) - self.MAX_PLACES,
                self.MAX_PLACES,
            )
        return kept[: self.MAX_PLACES]
