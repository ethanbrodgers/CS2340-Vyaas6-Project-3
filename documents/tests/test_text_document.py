from django.test import TestCase
from django.urls import reverse

from documents.models import Document, Fragment
from documents.tests.support import save_text_document


class TextDocumentTests(TestCase):
    def test_text_is_stored_as_given(self):
        document = save_text_document("Shelter", "Temporary housing is open.")

        document.refresh_from_db()
        self.assertEqual(document.text, "Temporary housing is open.")
        self.assertEqual(document.doc_type_label(), "Text")

    def test_get_view_link_points_to_its_text_page(self):
        document = save_text_document("Shelter", "Temporary housing is open.")

        self.assertEqual(
            document.get_view_link(), reverse("documents:text", args=[document.pk])
        )

    def test_delete_all_removes_documents_and_fragments(self):
        document = save_text_document("Shelter", "Temporary housing is open.")
        Fragment.objects.create(
            document=document,
            content="Temporary housing is open.",
            vectorization=[1.0, 0.0],
        )

        Document.delete_all()

        self.assertEqual(Document.objects.count(), 0)
        self.assertEqual(Fragment.objects.count(), 0)
