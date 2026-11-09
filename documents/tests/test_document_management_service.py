from django.test import TestCase

from documents.errors import DocumentIngestionError, DocumentNotFoundError
from documents.models import Document, Fragment, MemoryDocument, TextDocument
from documents.services.document_management_service import DocumentManagementService
from documents.tests.support import (
    ConstantEmbedder,
    FailingEmbedder,
    save_memory_document,
    save_text_document,
)


class DocumentManagementListTests(TestCase):
    def test_no_documents_returns_empty_list(self):
        self.assertEqual(DocumentManagementService().list_documents(), [])

    def test_lists_documents_by_title_with_type_and_citable(self):
        save_text_document("Zoning Rules", "Text.", citable=False)
        save_text_document("Appeals Guide", "Text.")

        rows = DocumentManagementService().list_documents()

        self.assertEqual([row.title for row in rows], ["Appeals Guide", "Zoning Rules"])
        self.assertEqual(rows[0].type_label, "Text")
        self.assertTrue(rows[0].citable)
        self.assertFalse(rows[1].citable)

    def test_document_with_passages_is_ready(self):
        document = save_text_document("FEMA Guide", "Text.")
        self.__add_passages(document, 3)

        row = DocumentManagementService().list_documents()[0]

        self.assertEqual(row.passage_count, 3)
        self.assertTrue(row.is_ready)

    def test_document_without_passages_is_not_ready(self):
        save_text_document("FEMA Guide", "Text.")

        row = DocumentManagementService().list_documents()[0]

        self.assertEqual(row.passage_count, 0)
        self.assertFalse(row.is_ready)

    def test_row_includes_date_added(self):
        document = save_text_document("FEMA Guide", "Text.")

        row = DocumentManagementService().list_documents()[0]

        self.assertIsNotNone(row.created_at)
        self.assertEqual(row.created_at, document.created_at)

    def test_document_saved_before_dates_has_no_date_added(self):
        document = save_text_document("FEMA Guide", "Text.")
        Document.objects.filter(pk=document.pk).update(created_at=None)

        row = DocumentManagementService().list_documents()[0]

        self.assertIsNone(row.created_at)

    def test_document_without_specific_type_is_labeled_unknown(self):
        Document.objects.create(title="Loose Document", text="Text.")

        with self.assertLogs("documents.services.document_management_service", "WARNING"):
            row = DocumentManagementService().list_documents()[0]

        self.assertEqual(row.type_label, "Unknown")

    def test_chat_memories_are_not_listed(self):
        save_text_document("FEMA Guide", "Text.")
        save_memory_document("Lives in Sacramento")

        rows = DocumentManagementService().list_documents()

        self.assertEqual([row.title for row in rows], ["FEMA Guide"])

    def test_chat_memory_cannot_be_reindexed(self):
        memory = save_memory_document("Lives in Sacramento")

        with self.assertRaises(DocumentNotFoundError):
            DocumentManagementService(embedder=ConstantEmbedder()).reindex_document(memory.pk)

    def test_chat_memory_cannot_be_deleted(self):
        memory = save_memory_document("Lives in Sacramento")

        with self.assertRaises(DocumentNotFoundError):
            DocumentManagementService().delete_document(memory.pk)

        self.assertTrue(MemoryDocument.objects.filter(pk=memory.pk).exists())

    def test_delete_removes_document_and_passages(self):
        document = save_text_document("FEMA Guide", "Text.")
        self.__add_passages(document, 2)

        title = DocumentManagementService().delete_document(document.pk)

        self.assertEqual(title, "FEMA Guide")
        self.assertFalse(Document.objects.exists())
        self.assertFalse(TextDocument.objects.exists())
        self.assertFalse(Fragment.objects.exists())

    def test_delete_leaves_other_documents(self):
        kept = save_text_document("Kept", "Text.")
        removed = save_text_document("Removed", "Text.")

        DocumentManagementService().delete_document(removed.pk)

        self.assertEqual(list(Document.objects.values_list("pk", flat=True)), [kept.pk])

    def test_delete_missing_document_raises_explicit_error(self):
        with self.assertRaisesMessage(
            DocumentNotFoundError,
            "That document no longer exists. It may have been deleted already.",
        ):
            DocumentManagementService().delete_document(999)

    def test_add_text_document_saves_and_indexes(self):
        service = DocumentManagementService(embedder=ConstantEmbedder())

        row = service.add_text_document("Shelter Guide", "Find a shelter near you.", citable=False)

        document = TextDocument.objects.get()
        self.assertEqual(row.id, document.pk)
        self.assertEqual(row.title, "Shelter Guide")
        self.assertEqual(row.type_label, "Text")
        self.assertFalse(row.citable)
        self.assertGreater(row.passage_count, 0)
        self.assertEqual(row.passage_count, document.fragments.count())

    def test_failed_indexing_saves_nothing_and_explains_why(self):
        service = DocumentManagementService(embedder=FailingEmbedder())

        with self.assertLogs("documents.services.document_management_service", "ERROR"):
            with self.assertRaisesMessage(
                DocumentIngestionError,
                "'Shelter Guide' could not be prepared for search: "
                "Could not load the embedding model. Nothing was saved.",
            ):
                service.add_text_document("Shelter Guide", "Find a shelter near you.")

        self.assertFalse(Document.objects.exists())
        self.assertFalse(Fragment.objects.exists())

    def test_text_without_words_saves_nothing(self):
        service = DocumentManagementService(embedder=ConstantEmbedder())

        with self.assertLogs("documents.services", "ERROR"):
            with self.assertRaises(DocumentIngestionError):
                service.add_text_document("Blank", "   ")

        self.assertFalse(Document.objects.exists())

    def test_reindex_gives_not_ready_document_passages(self):
        document = save_text_document("FEMA Guide", "Find a shelter near you.")
        service = DocumentManagementService(embedder=ConstantEmbedder())

        row = service.reindex_document(document.pk)

        self.assertTrue(row.is_ready)
        self.assertEqual(row.passage_count, document.fragments.count())

    def test_reindex_replaces_old_passages(self):
        document = save_text_document("FEMA Guide", "Find a shelter near you.")
        self.__add_passages(document, 5)
        service = DocumentManagementService(embedder=ConstantEmbedder())

        row = service.reindex_document(document.pk)

        self.assertEqual(row.passage_count, 1)
        self.assertFalse(document.fragments.filter(content__startswith="Passage ").exists())

    def test_failed_reindex_keeps_old_passages_and_explains_why(self):
        document = save_text_document("FEMA Guide", "Find a shelter near you.")
        self.__add_passages(document, 2)
        service = DocumentManagementService(embedder=FailingEmbedder())

        with self.assertLogs("documents.services.document_management_service", "ERROR"):
            with self.assertRaisesMessage(
                DocumentIngestionError,
                "'FEMA Guide' could not be re-indexed: Could not load the embedding model. "
                "Its existing passages were not changed.",
            ):
                service.reindex_document(document.pk)

        self.assertEqual(document.fragments.count(), 2)

    def test_reindex_missing_document_raises_explicit_error(self):
        with self.assertRaises(DocumentNotFoundError):
            DocumentManagementService().reindex_document(999)

    @staticmethod
    def __add_passages(document, count):
        for index in range(count):
            Fragment.objects.create(
                document=document,
                content=f"Passage {index}",
                vectorization=[0.1, 0.2],
            )
