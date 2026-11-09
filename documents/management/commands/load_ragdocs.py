# Loads the text versions of the reference documents so the chatbot can search and cite them.
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from documents.services.rag_docs_loader import RagDocsLoader, RagDocsLoadError


class Command(BaseCommand):
    help = "Load each .txt file in a folder (default: ragdocstxt/) as a citable text document."

    def add_arguments(self, parser):
        parser.add_argument(
            "folder",
            nargs="?",
            default=str(settings.BASE_DIR / "ragdocstxt"),
            help="Folder to load .txt files from, including subfolders.",
        )

    def handle(self, *args, **options):
        """Load the folder and report each document as it finishes."""
        self.stdout.write("Loading documents. The first run can take a few minutes.")
        try:
            count = RagDocsLoader().load(options["folder"], report=self.__report)
        except RagDocsLoadError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS(f"Loaded {count} documents."))

    def __report(self, title):
        self.stdout.write(f"  Loaded {title}")
