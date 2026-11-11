# Verifies loading a folder of text files as reference documents.
import tempfile
from pathlib import Path

from django.test import TestCase

from documents.models import TextDocument
from documents.services.rag_docs_loader import RagDocsLoader, RagDocsLoadError
from documents.tests.test_vector_db import FakeEmbedder


class RagDocsLoaderTests(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp_dir.name)
        (self.folder / "fema").mkdir()
        self.loader = RagDocsLoader(embedder=FakeEmbedder())

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_loads_text_files_from_subfolders(self):
        (self.folder / "fema" / "appeals.txt").write_text("How to appeal.", encoding="utf-8")
        (self.folder / "notes.md").write_text("Not loaded.", encoding="utf-8")
        loaded = []

        count = self.loader.load(self.folder, report=loaded.append)

        document = TextDocument.objects.get()
        self.assertEqual((count, loaded, document.title), (1, ["appeals"], "appeals"))
        self.assertEqual(document.fragments.count(), 1)

    def test_second_run_updates_the_same_document(self):
        path = self.folder / "fema" / "appeals.txt"
        path.write_text("Old text.", encoding="utf-8")
        self.loader.load(self.folder)
        first = TextDocument.objects.get()

        path.write_text("New text.", encoding="utf-8")
        self.loader.load(self.folder)

        document = TextDocument.objects.get()
        self.assertEqual(document.pk, first.pk)
        self.assertEqual(document.fragments.get().content, "New text.")

    def test_loaded_text_has_normalized_whitespace(self):
        (self.folder / "fema" / "appeals.txt").write_text(
            "\n\n  How to appeal.  \n \n\n\nCall FEMA.\n\n", encoding="utf-8"
        )

        self.loader.load(self.folder)

        self.assertEqual(TextDocument.objects.get().text, "How to appeal.\n\nCall FEMA.")

    def test_empty_file_names_the_file_and_saves_nothing(self):
        (self.folder / "fema" / "blank.txt").write_text("", encoding="utf-8")

        with self.assertRaisesMessage(RagDocsLoadError, "blank.txt"):
            self.loader.load(self.folder)

        self.assertFalse(TextDocument.objects.exists())

    def test_rejoins_characters_split_into_two_encoded_halves(self):
        # U+1D43F (a math italic L) written as two separately encoded halves.
        raw = "Formula: ".encode() + b"\xed\xa0\xb5\xed\xb0\xbf"
        (self.folder / "fema" / "formula.txt").write_bytes(raw)

        self.loader.load(self.folder)

        self.assertEqual(TextDocument.objects.get().text, "Formula: \U0001d43f")

    def test_unreadable_file_names_the_file(self):
        (self.folder / "fema" / "bad.txt").write_bytes(b"\xff\xfe\xfa")

        with self.assertRaisesMessage(RagDocsLoadError, "bad.txt"):
            self.loader.load(self.folder)

    def test_folder_without_text_files_is_an_error(self):
        with self.assertRaises(RagDocsLoadError):
            self.loader.load(self.folder)
