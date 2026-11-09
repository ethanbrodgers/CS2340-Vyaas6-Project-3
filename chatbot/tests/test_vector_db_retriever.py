# Verifies the adapter between chat and the documents app's vector search.
from django.test import TestCase

from chatbot.interfaces.document_retriever_interface import DocumentRetrievalError
from chatbot.services.vector_db_retriever import VectorDBRetriever
from documents.services.vector_db import VectorDB
from documents.tests.support import save_text_document
from documents.tests.test_vector_db import FakeEmbedder
from proj3.interfaces.embedder_interface import EmbedderInterface


class BrokenEmbedder(EmbedderInterface):
    def embed(self, texts):
        raise RuntimeError("Could not load the embedding model.")


class VectorDBRetrieverTests(TestCase):
    def test_returns_matching_fragments(self):
        document = save_text_document("Shelter", "Temporary housing is open nearby.")
        VectorDB.ingest_document(document, embedder=FakeEmbedder())

        fragments = VectorDBRetriever(FakeEmbedder()).retrieve("Where can I stay?", None)

        self.assertEqual([fragment.document_id for fragment in fragments], [document.pk])

    def test_wraps_search_failures(self):
        document = save_text_document("Shelter", "Temporary housing is open nearby.")
        VectorDB.ingest_document(document, embedder=FakeEmbedder())

        with self.assertLogs("chatbot.services.vector_db_retriever", "ERROR"):
            with self.assertRaises(DocumentRetrievalError):
                VectorDBRetriever(BrokenEmbedder()).retrieve("Where can I stay?", None)
