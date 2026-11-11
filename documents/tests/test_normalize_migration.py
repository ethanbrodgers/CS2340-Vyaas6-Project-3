from importlib import import_module

from django.apps import apps
from django.test import TestCase

from documents.models import Document, TextDocument

migration = import_module("documents.migrations.0006_normalize_text_document_whitespace")


class NormalizeExistingTextTests(TestCase):
    def test_cleans_text_saved_before_normalization_existed(self):
        document = TextDocument.objects.create(title="Old", text="placeholder")
        # update() skips save(), so this stores messy text the way older rows were stored.
        Document.objects.filter(pk=document.pk).update(text="\n  Old guide.  \n\n \n\nStep two.\n")

        migration.normalize_existing_text(apps, None)

        document.refresh_from_db()
        self.assertEqual(document.text, "Old guide.\n\nStep two.")
