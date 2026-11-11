from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile
from documents.models import Document, MemoryDocument, TextDocument
from documents.tests.support import (
    ConstantEmbedder,
    FailingEmbedder,
    save_memory_document,
    save_text_document,
)
from proj3.services.fast_embed_embedder import FastEmbedEmbedder


class RoleLoginTestCase(TestCase):
    """Test case that can sign in as an account with a given role."""

    def log_in_as(self, role):
        """Create an account with the role and sign the test client in as it."""
        user = get_user_model().objects.create_user(
            username=f"database-{role}",
            password="RelocationHelp2026!",
        )
        UserProfile.objects.create(user=user, role=role)
        self.client.force_login(user)


class DatabasePageTests(RoleLoginTestCase):
    def test_developer_sees_empty_state_without_documents(self):
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(reverse("admin_tools:database"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No documents yet.")
        self.assertNotContains(response, "<table")

    def test_developer_sees_document_table(self):
        save_text_document("FEMA Appeals Guide", "Text.")
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(reverse("admin_tools:database"))

        self.assertContains(response, "FEMA Appeals Guide")
        self.assertContains(response, "Not ready")
        self.assertNotContains(response, "No documents yet.")

    def test_table_shows_date_added(self):
        document = save_text_document("FEMA Appeals Guide", "Text.")
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(reverse("admin_tools:database"))

        self.assertContains(response, "<th scope=\"col\">Added</th>", html=True)
        self.assertContains(response, document.created_at.strftime("%Y-%m-%d %H:%M"))

    def test_table_shows_unknown_for_document_without_date(self):
        document = save_text_document("FEMA Appeals Guide", "Text.")
        Document.objects.filter(pk=document.pk).update(created_at=None)
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(reverse("admin_tools:database"))

        self.assertContains(response, "Unknown")

    def test_administrator_can_open_page(self):
        self.log_in_as(UserProfile.ADMINISTRATOR)

        response = self.client.get(reverse("admin_tools:database"))

        self.assertEqual(response.status_code, 200)

    def test_page_loads_dashboard_styles(self):
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(reverse("admin_tools:database"))

        self.assertContains(response, "css/dashboard.css")

    def test_end_user_is_forbidden(self):
        self.log_in_as(UserProfile.USER)

        response = self.client.get(reverse("admin_tools:database"))

        self.assertEqual(response.status_code, 403)

    def test_each_row_has_delete_button_and_page_has_dialog(self):
        document = save_text_document("FEMA Appeals Guide", "Text.")
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(reverse("admin_tools:database"))

        self.assertContains(response, reverse("admin_tools:document_delete", args=[document.pk]))
        self.assertContains(response, "Delete 'FEMA Appeals Guide'? This cannot be undone.")
        self.assertContains(response, 'id="confirm-dialog"')
        self.assertContains(response, "js/database.js")


class DocumentDeleteTests(RoleLoginTestCase):
    def test_developer_deletes_document_and_sees_success_message(self):
        document = save_text_document("FEMA Appeals Guide", "Text.")
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.post(self.__delete_url(document.pk), follow=True)

        self.assertRedirects(response, reverse("admin_tools:database"))
        self.assertContains(response, "&#x27;FEMA Appeals Guide&#x27; was deleted.")
        self.assertFalse(TextDocument.objects.exists())

    def test_chat_memory_is_not_shown_and_cannot_be_deleted(self):
        memory = save_memory_document("Lives in Sacramento")
        self.log_in_as(UserProfile.DEVELOPER)

        page = self.client.get(reverse("admin_tools:database"))
        response = self.client.post(self.__delete_url(memory.pk), follow=True)

        self.assertNotContains(page, "Lives in Sacramento")
        self.assertContains(response, "That document no longer exists.")
        self.assertTrue(MemoryDocument.objects.filter(pk=memory.pk).exists())

    def test_deleting_missing_document_shows_explicit_error(self):
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.post(self.__delete_url(999), follow=True)

        self.assertContains(
            response,
            "That document no longer exists. It may have been deleted already.",
        )

    def test_end_user_cannot_delete(self):
        document = save_text_document("FEMA Appeals Guide", "Text.")
        self.log_in_as(UserProfile.USER)

        response = self.client.post(self.__delete_url(document.pk))

        self.assertEqual(response.status_code, 403)
        self.assertTrue(TextDocument.objects.exists())

    def test_delete_requires_post(self):
        document = save_text_document("FEMA Appeals Guide", "Text.")
        self.log_in_as(UserProfile.DEVELOPER)

        response = self.client.get(self.__delete_url(document.pk))

        self.assertEqual(response.status_code, 405)
        self.assertTrue(TextDocument.objects.exists())

    def test_signed_out_visitor_is_sent_to_login(self):
        document = save_text_document("FEMA Appeals Guide", "Text.")

        response = self.client.post(self.__delete_url(document.pk))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={self.__delete_url(document.pk)}",
        )
        self.assertTrue(TextDocument.objects.exists())

    @staticmethod
    def __delete_url(document_id):
        return reverse("admin_tools:document_delete", args=[document_id])


class DocumentUploadTests(RoleLoginTestCase):
    def setUp(self):
        self.log_in_as(UserProfile.DEVELOPER)

    def test_page_shows_upload_form(self):
        response = self.client.get(reverse("admin_tools:database"))

        self.assertContains(response, reverse("admin_tools:document_upload"))
        self.assertContains(response, 'enctype="multipart/form-data"')
        self.assertContains(response, "Chatbot can cite this")

    def test_upload_form_is_in_dialog_opened_by_button(self):
        response = self.client.get(reverse("admin_tools:database"))

        self.assertContains(response, 'id="document-upload-open"')
        self.assertContains(response, 'aria-controls="document-upload-dialog"')
        self.assertContains(response, '<dialog\n\t\tid="document-upload-dialog"')
        self.assertNotContains(response, "data-open-on-load")

    def test_rejected_upload_reopens_dialog(self):
        response = self.__upload(None)

        self.assertContains(response, "data-open-on-load", status_code=400)

    def test_upload_without_title_uses_file_name(self):
        response = self.__upload(self.__file("shelter-guide.txt", b"Find a shelter near you."))

        self.assertRedirects(response, reverse("admin_tools:database"))
        document = TextDocument.objects.get()
        self.assertEqual(document.title, "shelter-guide")
        self.assertEqual(document.text, "Find a shelter near you.")
        self.assertTrue(document.citable)
        self.assertGreater(document.fragments.count(), 0)

    def test_upload_shows_passage_count_in_success_message(self):
        response = self.__upload(
            self.__file("guide.md", b"# Shelter\nFind a shelter near you."),
            title="Shelter Guide",
            follow=True,
        )

        self.assertContains(response, "&#x27;Shelter Guide&#x27; was added and split into 1 passage.")

    def test_unchecked_citable_is_saved(self):
        self.__upload(self.__file("guide.txt", b"Text."), citable=False)

        self.assertFalse(TextDocument.objects.get().citable)

    def test_no_file_and_no_text_shows_explicit_error(self):
        response = self.__upload(None)

        self.__assert_rejected(response, "Choose a file or paste text to upload.")

    def test_file_and_text_together_shows_explicit_error(self):
        response = self.__upload(self.__file("guide.txt", b"Text."), pasted_text="More text.")

        self.__assert_rejected(response, "Upload a file or paste text, not both.")

    def test_pasted_text_is_added_with_title(self):
        response = self.__upload(
            None,
            title="Pasted Guide",
            pasted_text="Find a shelter near you.",
            follow=True,
        )

        self.assertContains(response, "&#x27;Pasted Guide&#x27; was added and split into 1 passage.")
        document = TextDocument.objects.get()
        self.assertEqual(document.text, "Find a shelter near you.")

    def test_saved_text_has_normalized_whitespace(self):
        self.__upload(
            self.__file("guide.txt", b"\r\n  Find a shelter.  \r\n\r\n \r\n\r\nCall 211.\r\n\r\n"),
        )

        self.assertEqual(TextDocument.objects.get().text, "Find a shelter.\n\nCall 211.")

    def test_pasted_text_without_title_shows_explicit_error(self):
        response = self.__upload(None, pasted_text="Find a shelter near you.")

        self.__assert_rejected(response, "Enter a title for pasted text.")
        self.assertContains(response, "Find a shelter near you.", status_code=400)

    def test_pasted_whitespace_shows_explicit_error(self):
        response = self.__upload(None, title="Blank", pasted_text="   \n  ")

        self.__assert_rejected(response, "The document has no text to add.")

    def test_pasted_text_over_limit_shows_explicit_error(self):
        response = self.__upload(None, title="Huge", pasted_text="a" * 500_001)

        self.__assert_rejected(
            response,
            "Pasted text is 500,001 characters. The limit is 500,000 characters.",
        )

    def test_wrong_file_type_shows_explicit_error(self):
        response = self.__upload(self.__file("report.pdf", b"%PDF-1.4"))

        self.__assert_rejected(
            response,
            "&#x27;report.pdf&#x27; is not supported. Upload a .txt or .md file.",
        )

    def test_large_file_shows_explicit_error(self):
        response = self.__upload(self.__file("big.txt", b"a" * (3 * 1024 * 1024)))

        self.__assert_rejected(response, "&#x27;big.txt&#x27; is 3.0 MB. The limit is 2 MB.")

    def test_unreadable_file_shows_explicit_error(self):
        response = self.__upload(self.__file("notes.txt", b"\xff\xfe\xfa\xfb"))

        self.__assert_rejected(
            response,
            "&#x27;notes.txt&#x27; could not be read as text. Save it as UTF-8 and try again.",
        )

    def test_empty_file_shows_explicit_error(self):
        response = self.__upload(self.__file("empty.txt", b""))

        self.__assert_rejected(response, "The document has no text to add.")

    def test_whitespace_file_shows_explicit_error(self):
        response = self.__upload(self.__file("blank.txt", b"  \n\t  "))

        self.__assert_rejected(response, "The document has no text to add.")

    def test_long_title_shows_explicit_error(self):
        response = self.__upload(self.__file("guide.txt", b"Text."), title="x" * 256)

        self.__assert_rejected(response, "Title must be 255 characters or fewer.")

    def test_rejected_upload_keeps_typed_title(self):
        response = self.__upload(self.__file("report.pdf", b"%PDF"), title="My Title")

        self.assertContains(response, 'value="My Title"', status_code=400)

    def test_indexing_failure_shows_explicit_error_and_saves_nothing(self):
        with self.assertLogs("documents.services.document_management_service", "ERROR"):
            response = self.__upload(
                self.__file("guide.txt", b"Text."),
                title="Shelter Guide",
                embedder=FailingEmbedder(),
                follow=True,
            )

        self.assertContains(
            response,
            "&#x27;Shelter Guide&#x27; could not be prepared for search: "
            "Could not load the embedding model. Nothing was saved.",
        )
        self.assertFalse(Document.objects.exists())

    def test_upload_requires_post(self):
        response = self.client.get(reverse("admin_tools:document_upload"))

        self.assertEqual(response.status_code, 405)

    def test_end_user_cannot_upload(self):
        self.log_in_as(UserProfile.USER)

        response = self.__upload(self.__file("guide.txt", b"Text."))

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Document.objects.exists())

    def __assert_rejected(self, response, message):
        self.assertContains(response, message, status_code=400)
        self.assertContains(response, "The document was not added.", status_code=400)
        self.assertFalse(Document.objects.exists())

    def __upload(
        self, upload, title="", pasted_text="", citable=True, embedder=None, follow=False
    ):
        data = {"title": title, "pasted_text": pasted_text}
        if citable:
            data["citable"] = "on"
        if upload is not None:
            data["file"] = upload
        with patch.object(FastEmbedEmbedder, "get_shared", return_value=embedder or ConstantEmbedder()):
            return self.client.post(reverse("admin_tools:document_upload"), data, follow=follow)

    @staticmethod
    def __file(name, content):
        return SimpleUploadedFile(name, content, content_type="text/plain")


class DocumentReindexTests(RoleLoginTestCase):
    def setUp(self):
        self.log_in_as(UserProfile.DEVELOPER)
        self.document = save_text_document("FEMA Guide", "Find a shelter near you.")

    def test_each_row_has_reindex_button(self):
        response = self.client.get(reverse("admin_tools:database"))

        self.assertContains(response, self.__reindex_url(self.document.pk))

    def test_reindex_makes_document_ready_and_shows_success(self):
        response = self.__reindex(self.document.pk)

        self.assertContains(response, "&#x27;FEMA Guide&#x27; was re-indexed into 1 passage.")
        self.assertContains(response, "Ready")
        self.assertEqual(self.document.fragments.count(), 1)

    def test_failed_reindex_shows_explicit_error(self):
        with self.assertLogs("documents.services.document_management_service", "ERROR"):
            response = self.__reindex(self.document.pk, embedder=FailingEmbedder())

        self.assertContains(
            response,
            "&#x27;FEMA Guide&#x27; could not be re-indexed: "
            "Could not load the embedding model. Its existing passages were not changed.",
        )

    def test_reindex_missing_document_shows_explicit_error(self):
        response = self.__reindex(999)

        self.assertContains(
            response,
            "That document no longer exists. It may have been deleted already.",
        )

    def test_reindex_requires_post(self):
        response = self.client.get(self.__reindex_url(self.document.pk))

        self.assertEqual(response.status_code, 405)

    def test_end_user_cannot_reindex(self):
        self.log_in_as(UserProfile.USER)

        response = self.client.post(self.__reindex_url(self.document.pk))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.document.fragments.count(), 0)

    def __reindex(self, document_id, embedder=None):
        with patch.object(FastEmbedEmbedder, "get_shared", return_value=embedder or ConstantEmbedder()):
            return self.client.post(self.__reindex_url(document_id), follow=True)

    @staticmethod
    def __reindex_url(document_id):
        return reverse("admin_tools:document_reindex", args=[document_id])
