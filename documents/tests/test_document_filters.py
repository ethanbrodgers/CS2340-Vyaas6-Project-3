from django.test import TestCase

from documents.models import Fragment, PdfDocument, WebDocument
from documents.services.document_filters import DocumentFilters
from documents.services.document_management_service import DocumentManagementService
from documents.tests.support import save_memory_document, save_text_document


class DocumentFilterTests(TestCase):
    def setUp(self):
        self.text = save_text_document("Shelter Guide", "Text.")
        self.pdf = PdfDocument.objects.create(
            title="Claims Handbook",
            text="Text.",
            original_filename="nfip-claims-2024.pdf",
            content_hash="a" * 64,
        )
        self.web = WebDocument.objects.create(
            title="Housing Help", text="Text.", source_url="https://www.fema.gov/assistance/housing"
        )
        Fragment.objects.create(document=self.pdf, content="Passage", vectorization=[1.0, 0.0])

    def test_no_filters_lists_every_reference_document(self):
        save_memory_document("Lives in Sacramento")

        self.assertEqual(self.__titles(DocumentFilters()), ["Claims Handbook", "Housing Help", "Shelter Guide"])

    def test_search_matches_title_ignoring_case(self):
        self.assertEqual(self.__titles(DocumentFilters(query="shelter")), ["Shelter Guide"])

    def test_search_matches_pdf_file_name(self):
        self.assertEqual(self.__titles(DocumentFilters(query="nfip-claims")), ["Claims Handbook"])

    def test_search_matches_web_address(self):
        self.assertEqual(self.__titles(DocumentFilters(query="fema.gov")), ["Housing Help"])

    def test_search_does_not_match_chat_memories(self):
        save_memory_document("Shelter preference")

        self.assertEqual(self.__titles(DocumentFilters(query="shelter")), ["Shelter Guide"])

    def test_filter_by_each_type(self):
        self.assertEqual(self.__titles(DocumentFilters(type_key="text")), ["Shelter Guide"])
        self.assertEqual(self.__titles(DocumentFilters(type_key="pdf")), ["Claims Handbook"])
        self.assertEqual(self.__titles(DocumentFilters(type_key="web")), ["Housing Help"])

    def test_filter_by_status(self):
        self.assertEqual(self.__titles(DocumentFilters(status_key="ready")), ["Claims Handbook"])
        self.assertEqual(
            self.__titles(DocumentFilters(status_key="not_ready")), ["Housing Help", "Shelter Guide"]
        )

    def test_search_and_filters_combine(self):
        save_text_document("Housing Checklist", "Text.")

        filters = DocumentFilters(query="housing", type_key="web", status_key="not_ready")

        self.assertEqual(self.__titles(filters), ["Housing Help"])

    def test_rows_show_file_name_or_web_address(self):
        sources = {row.title: row.source for row in DocumentManagementService().list_documents()}

        self.assertEqual(sources["Claims Handbook"], "nfip-claims-2024.pdf")
        self.assertEqual(sources["Housing Help"], "https://www.fema.gov/assistance/housing")
        self.assertEqual(sources["Shelter Guide"], "")

    def test_passage_counts_are_not_changed_by_filters(self):
        rows = DocumentManagementService().list_documents(DocumentFilters(query="claims"))

        self.assertEqual(rows[0].passage_count, 1)

    def test_description_names_active_filters(self):
        filters = DocumentFilters(query="fema", type_key="pdf", status_key="not_ready")

        self.assertTrue(filters.is_active)
        self.assertEqual(filters.description(), '"fema", Type: PDF, Status: Not ready')
        self.assertFalse(DocumentFilters().is_active)

    @staticmethod
    def __titles(filters):
        return [row.title for row in DocumentManagementService().list_documents(filters)]
