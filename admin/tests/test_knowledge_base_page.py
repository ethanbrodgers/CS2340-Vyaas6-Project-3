from unittest.mock import patch

from django.urls import reverse

from accounts.models import UserProfile
from admin.tests.test_database_page import RoleLoginTestCase
from documents.errors import KnowledgeBaseBusyError
from documents.models import Document, MemoryDocument, PdfDocument, WebDocument
from documents.services.knowledge_base_service import KnowledgeBaseService
from documents.tests.ingestion_support import ARTICLE_HTML, StubPageFetcher
from documents.tests.support import ConstantEmbedder, save_memory_document, save_text_document
from proj3.services.fast_embed_embedder import FastEmbedEmbedder

URL = "https://www.fema.gov/assistance/housing"
CLEAR_URL = reverse("admin_tools:knowledge_base_clear")
RELOAD_URL = reverse("admin_tools:knowledge_base_reload")
DATABASE_URL = reverse("admin_tools:database")


class KnowledgeBaseActionsVisibilityTests(RoleLoginTestCase):
    def test_administrator_sees_reload_clear_and_clear_dialog(self):
        save_text_document("Guide", "Text.")
        self.log_in_as(UserProfile.ADMINISTRATOR)

        response = self.client.get(DATABASE_URL)

        self.assertContains(response, RELOAD_URL)
        self.assertContains(response, 'id="knowledge-base-clear-open"')
        self.assertContains(response, 'id="knowledge-base-clear-dialog"')
        self.assertContains(response, "This permanently deletes every document in the knowledge base (1 in total)")
        self.assertContains(response, "Clearing does not reload anything.")

    def test_developer_sees_reload_but_not_clear(self):
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(DATABASE_URL)

        self.assertContains(response, RELOAD_URL)
        self.assertNotContains(response, CLEAR_URL)
        self.assertNotContains(response, "knowledge-base-clear")

    def test_existing_delete_dialog_is_still_on_the_page(self):
        document = save_text_document("Guide", "Text.")
        self.log_in_as(UserProfile.ADMINISTRATOR)

        response = self.client.get(DATABASE_URL)

        self.assertContains(response, 'id="confirm-dialog"')
        self.assertContains(response, reverse("admin_tools:document_delete", args=[document.pk]))


class KnowledgeBaseClearViewTests(RoleLoginTestCase):
    def setUp(self):
        save_text_document("Guide", "Text.")
        WebDocument.objects.create(title="Housing", text="Text.", source_url=URL)
        self.memory = save_memory_document("Lives in Sacramento")

    def test_administrator_clears_after_confirming(self):
        self.log_in_as(UserProfile.ADMINISTRATOR)

        response = self.client.post(CLEAR_URL, {"confirm": "on"}, follow=True)

        self.assertRedirects(response, DATABASE_URL)
        self.assertContains(response, "The knowledge base was cleared. 2 documents were deleted.")
        self.assertContains(response, "No documents yet.")
        self.assertFalse(Document.reference_documents().exists())
        self.assertTrue(MemoryDocument.objects.filter(pk=self.memory.pk).exists())

    def test_clear_without_confirmation_deletes_nothing(self):
        self.log_in_as(UserProfile.ADMINISTRATOR)

        response = self.client.post(CLEAR_URL, {}, follow=True)

        self.assertContains(response, "The knowledge base was not cleared because the deletion was not confirmed.")
        self.assertEqual(Document.reference_documents().count(), 2)

    def test_developer_is_forbidden_even_when_posting_directly(self):
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.post(CLEAR_URL, {"confirm": "on"})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Document.reference_documents().count(), 2)

    def test_end_user_is_forbidden(self):
        self.log_in_as(UserProfile.USER)

        response = self.client.post(CLEAR_URL, {"confirm": "on"})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Document.reference_documents().count(), 2)

    def test_signed_out_visitor_is_sent_to_login(self):
        response = self.client.post(CLEAR_URL, {"confirm": "on"})

        self.assertRedirects(response, f"{reverse('login')}?next={CLEAR_URL}")
        self.assertEqual(Document.reference_documents().count(), 2)

    def test_clear_requires_post(self):
        self.log_in_as(UserProfile.ADMINISTRATOR)

        response = self.client.get(CLEAR_URL)

        self.assertEqual(response.status_code, 405)
        self.assertEqual(Document.reference_documents().count(), 2)

    def test_busy_knowledge_base_shows_error_and_deletes_nothing(self):
        self.log_in_as(UserProfile.ADMINISTRATOR)
        busy = KnowledgeBaseBusyError("Another knowledge base clear or reload is still running.")

        with patch.object(KnowledgeBaseService, "clear", side_effect=busy):
            response = self.client.post(CLEAR_URL, {"confirm": "on"}, follow=True)

        self.assertContains(response, "Another knowledge base clear or reload is still running.")
        self.assertEqual(Document.reference_documents().count(), 2)


class KnowledgeBaseReloadViewTests(RoleLoginTestCase):
    def setUp(self):
        self.web = WebDocument.objects.create(title="Housing", text="Old text.", source_url=URL)

    def test_developer_reloads_web_pages(self):
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.__reload(StubPageFetcher(ARTICLE_HTML))

        self.assertRedirects(response, DATABASE_URL)
        self.assertContains(response, "Reloaded all 1 web page.")
        self.web.refresh_from_db()
        self.assertIn("FEMA can pay for a hotel", self.web.text)
        self.assertGreater(self.web.fragments.count(), 0)
        self.assertEqual(WebDocument.objects.count(), 1)

    def test_administrator_reloads_web_pages(self):
        self.log_in_as(UserProfile.ADMINISTRATOR)

        response = self.__reload(StubPageFetcher(ARTICLE_HTML))

        self.assertContains(response, "Reloaded all 1 web page.")

    def test_failed_download_shows_warning_and_reason(self):
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.__reload(StubPageFetcher(error="The site took too long to respond"))

        self.assertContains(response, "Reloaded 0 of 1 web page. 1 could not be reloaded")
        self.assertContains(response, "The site took too long to respond.")
        self.assertContains(response, "alert-warning")
        self.web.refresh_from_db()
        self.assertEqual(self.web.text, "Old text.")

    def test_reload_with_no_web_pages_says_so(self):
        self.web.delete()
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.__reload(StubPageFetcher(ARTICLE_HTML))

        self.assertContains(response, "There are no web page documents to reload.")

    def test_busy_knowledge_base_shows_error(self):
        self.log_in_as(UserProfile.DEVELOPER)
        busy = KnowledgeBaseBusyError("Another knowledge base clear or reload is still running.")

        with patch.object(KnowledgeBaseService, "reload_web_documents", side_effect=busy):
            response = self.client.post(RELOAD_URL, follow=True)

        self.assertContains(response, "Another knowledge base clear or reload is still running.")

    def test_end_user_is_forbidden(self):
        self.log_in_as(UserProfile.USER)
        fetcher = StubPageFetcher(ARTICLE_HTML)

        response = self.__reload(fetcher, follow=False)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(fetcher.fetched, [])

    def test_reload_requires_post(self):
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(RELOAD_URL)

        self.assertEqual(response.status_code, 405)

    def __reload(self, fetcher, follow=True):
        with patch.object(FastEmbedEmbedder, "get_shared", return_value=ConstantEmbedder()):
            with patch("documents.services.web_ingestion_service.RequestsPageFetcher", return_value=fetcher):
                return self.client.post(RELOAD_URL, follow=follow)


class DocumentSearchPageTests(RoleLoginTestCase):
    def setUp(self):
        save_text_document("Shelter Guide", "Text.")
        PdfDocument.objects.create(
            title="Claims Handbook", text="Text.", original_filename="nfip-claims.pdf", content_hash="b" * 64
        )
        WebDocument.objects.create(title="Housing Help", text="Text.", source_url=URL)
        self.log_in_as(UserProfile.DEVELOPER)

    def test_page_shows_search_and_filters(self):
        response = self.client.get(DATABASE_URL)

        self.assertContains(response, 'id="document-filters"')
        self.assertContains(response, "Search by title, file name, or web address")
        self.assertContains(response, "nfip-claims.pdf")
        self.assertContains(response, URL)
        self.assertNotContains(response, "Clear filters")

    def test_search_by_title(self):
        self.__assert_shows({"q": "shelter"}, ["Shelter Guide"])

    def test_search_by_file_name(self):
        self.__assert_shows({"q": "nfip"}, ["Claims Handbook"])

    def test_search_by_web_address(self):
        self.__assert_shows({"q": "fema.gov"}, ["Housing Help"])

    def test_filter_by_type(self):
        self.__assert_shows({"type": "pdf"}, ["Claims Handbook"])

    def test_filter_by_status(self):
        self.__assert_shows({"status": "not_ready"}, ["Shelter Guide", "Claims Handbook", "Housing Help"])
        self.__assert_shows({"status": "ready"}, [])

    def test_search_and_filters_combine_and_show_summary(self):
        response = self.__assert_shows({"q": "housing", "type": "web", "status": "not_ready"}, ["Housing Help"])

        self.assertContains(response, "Showing 1 of 3 documents matching &quot;housing&quot;, Type: Web page")
        self.assertContains(response, "Clear filters")

    def test_no_matches_shows_empty_state_with_clear_link(self):
        response = self.client.get(DATABASE_URL, {"q": "no such document"})

        self.assertContains(response, "No documents match the current search and filters.")
        self.assertNotContains(response, "No documents yet.")

    def test_clearing_filters_restores_full_list(self):
        self.__assert_shows({}, ["Shelter Guide", "Claims Handbook", "Housing Help"])

    def test_unknown_filter_value_shows_full_list(self):
        self.__assert_shows({"type": "spreadsheet"}, ["Shelter Guide", "Claims Handbook", "Housing Help"])

    def __assert_shows(self, params, titles):
        response = self.client.get(DATABASE_URL, params)
        shown = [row.title for row in response.context["documents"]]
        self.assertCountEqual(shown, titles)
        return response
