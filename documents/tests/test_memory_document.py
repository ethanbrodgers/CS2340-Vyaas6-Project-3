from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from documents.models import Document, MemoryDocument
from documents.tests.support import save_text_document
from settings.models import UserSettings


class MemoryDocumentTests(TestCase):
    def test_label_is_chat_memory_and_it_is_a_memory(self):
        document = self.__memory(self.__user("owner"))

        document.refresh_from_db()
        self.assertEqual(document.doc_type_label(), "Chat Memory")
        self.assertTrue(document.is_memory())

    def test_available_only_to_the_owner(self):
        owner = self.__user("owner")
        document = self.__memory(owner)

        self.assertTrue(document.available_to(owner))
        self.assertFalse(document.available_to(self.__user("other")))
        self.assertFalse(document.available_to(AnonymousUser()))
        self.assertFalse(document.available_to(None))

    def test_chat_memory_setting_gates_the_owner(self):
        owner = self.__user("owner")
        document = self.__memory(owner)

        self.assertTrue(document.available_to(owner))

        row = UserSettings.objects.create(
            user=owner,
            display_name=owner.username,
            chat_memory=False,
        )
        self.assertFalse(document.available_to(owner))
        self.assertTrue(MemoryDocument.objects.filter(pk=document.pk).exists())

        row.chat_memory = True
        row.save()
        self.assertTrue(document.available_to(owner))

    def test_view_link_is_not_implemented(self):
        document = self.__memory(self.__user("owner"))

        with self.assertRaises(NotImplementedError):
            document.get_view_link()

    def test_parent_row_uses_memory_behavior(self):
        owner = self.__user("owner")
        saved = self.__memory(owner)
        document = Document.objects.get(pk=saved.pk)

        self.assertTrue(document.available_to(owner))
        self.assertFalse(document.available_to(self.__user("other")))
        self.assertEqual(document.doc_type_label(), "Chat Memory")
        self.assertTrue(document.is_memory())
        with self.assertRaises(NotImplementedError):
            document.get_view_link()

    def test_parent_row_for_text_stays_public(self):
        saved = save_text_document("Shelter", "Temporary housing is open.")
        document = Document.objects.get(pk=saved.pk)
        reader = self.__user("reader")

        self.assertTrue(document.available_to(reader))
        self.assertTrue(document.available_to(AnonymousUser()))
        self.assertTrue(document.available_to(None))
        self.assertEqual(document.doc_type_label(), "Text")
        self.assertFalse(document.is_memory())

    def __memory(self, user):
        return MemoryDocument.objects.create(
            user=user,
            title="Houston flood",
            text="The user's home in Houston flooded.",
        )

    @staticmethod
    def __user(username):
        return get_user_model().objects.create_user(username=username, password="password")
