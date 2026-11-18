# Loads a folder of text files into the database as searchable reference documents.
from pathlib import Path

from django.db import transaction

from documents.models import TextDocument
from documents.services.vector_db import VectorDB


class RagDocsLoadError(Exception):
    """Raised when a folder or one of its files cannot be loaded."""


class RagDocsLoader:
    """Create or update a text document for each .txt file in a folder and ingest it."""

    def __init__(self, embedder=None):
        self.__embedder = embedder

    def load(self, folder, report=None):
        """Load every .txt file under the folder and return how many were loaded.

        `report`, if given, is called with each document's title after it loads.
        """
        paths = self.__text_files(Path(folder))
        for path in paths:
            document = self.__load_file(path)
            if report is not None:
                report(document.title)
        return len(paths)

    @staticmethod
    def __text_files(folder):
        if not folder.is_dir():
            raise RagDocsLoadError(f"{folder} is not a folder.")
        paths = sorted(folder.rglob("*.txt"))
        if not paths:
            raise RagDocsLoadError(f"No .txt files were found in {folder}.")
        return paths

    def __load_file(self, path):
        text = self.__read(path)
        with transaction.atomic():
            # Updating by title keeps the same document row, so saved citations stay linked.
            document, _ = TextDocument.plain_documents().update_or_create(
                title=path.stem, defaults={"text": text}
            )
            self.__ingest(document, path)
        return document

    @classmethod
    def __read(cls, path):
        try:
            return cls.__decode(path.read_bytes())
        except (OSError, UnicodeError) as error:
            raise RagDocsLoadError(f"Could not read {path}: {error}") from error

    @staticmethod
    def __decode(raw):
        # Some PDF-to-text exports write characters like math letters as two separately
        # encoded halves (CESU-8), which strict UTF-8 rejects. This rejoins those halves;
        # any other invalid bytes still raise.
        text = raw.decode("utf-8", errors="surrogatepass")
        return text.encode("utf-16", errors="surrogatepass").decode("utf-16")

    def __ingest(self, document, path):
        try:
            VectorDB.ingest_document(document, embedder=self.__embedder)
        except ValueError as error:
            raise RagDocsLoadError(f"Could not ingest {path}: {error}") from error
