# Verifies the route that opens a cited document.
from django.test import TestCase
from django.urls import reverse

from documents.tests.support import save_text_document


class DocumentLinkTests(TestCase):
    def test_missing_document_is_not_found(self):
        response = self.client.get(reverse("documents:view", args=[99999]))

        self.assertEqual(response.status_code, 404)

    def test_non_citable_document_is_not_found(self):
        document = save_text_document("Internal notes", "Text", citable=False)

        response = self.client.get(reverse("documents:view", args=[document.pk]))

        self.assertEqual(response.status_code, 404)

    def test_citable_document_uses_its_view_link(self):
        # get_view_link() has no page to point to yet, so it raises for now.
        document = save_text_document("FEMA guide", "Text")

        with self.assertRaises(NotImplementedError):
            self.client.get(reverse("documents:view", args=[document.pk]))
