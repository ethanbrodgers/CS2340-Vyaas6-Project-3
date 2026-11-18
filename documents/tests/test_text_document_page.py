# Verifies the page that shows a text document's full text.
from django.test import TestCase
from django.urls import reverse

from documents.models import Document
from documents.tests.support import save_memory_document, save_text_document


class TextDocumentPageTests(TestCase):
    def test_shows_title_type_and_text(self):
        document = save_text_document("Shelter guide", "Line one.\nLine two.")

        response = self.__get(document.pk)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Shelter guide")
        self.assertContains(response, "Document type: Text")
        self.assertContains(response, "Line one.\nLine two.")

    def test_markup_in_text_is_escaped(self):
        document = save_text_document("Scraped page", "<script>alert(1)</script>")

        response = self.__get(document.pk)

        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_empty_text_shows_a_message(self):
        document = save_text_document("Blank", "")

        self.assertContains(self.__get(document.pk), "This document has no text.")

    def test_missing_document_is_not_found(self):
        self.assertEqual(self.__get(99999).status_code, 404)

    def test_chat_memory_is_not_found_even_for_its_owner(self):
        memory = save_memory_document("Lives in Sacramento")
        self.client.force_login(memory.user)

        self.assertEqual(self.__get(memory.pk).status_code, 404)

    def test_document_of_another_type_is_not_found(self):
        document = Document.objects.create(title="Generic", text="Text")

        self.assertEqual(self.__get(document.pk).status_code, 404)

    def __get(self, document_id):
        return self.client.get(reverse("documents:text", args=[document_id]))
