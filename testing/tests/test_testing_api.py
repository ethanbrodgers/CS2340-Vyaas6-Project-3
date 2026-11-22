# Verifies access rules and responses for the Testing JSON API.
import json
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile
from proj3.interfaces.ai_model_interface import AIModelConfigurationError
from testing.models import ChatTest
from testing.tests.support import create_user, save_chat_test

VALID = {"name": "Deadline", "question": "When is the deadline?", "ideal_answer": "60 days."}


class TestingApiAccessTests(TestCase):
    def setUp(self):
        self.test = save_chat_test("Existing")
        self.routes = [
            ("get", reverse("testing:tests_api")),
            ("post", reverse("testing:tests_api")),
            ("put", reverse("testing:test_api", args=[self.test.pk])),
            ("delete", reverse("testing:test_api", args=[self.test.pk])),
            ("post", reverse("testing:run_api")),
        ]

    def test_user_role_is_forbidden_on_every_route(self):
        self.client.force_login(create_user("plain", UserProfile.USER))

        for method, url in self.routes:
            response = self.__send(method, url, VALID)
            self.assertEqual(response.status_code, 403, (method, url))
        self.assertEqual(ChatTest.objects.get().name, "Existing")

    def test_signed_out_requests_get_401(self):
        for method, url in self.routes:
            self.assertEqual(self.__send(method, url, VALID).status_code, 401, (method, url))

    def __send(self, method, url, payload):
        if method == "get":
            return self.client.get(url)
        return getattr(self.client, method)(
            url, data=json.dumps(payload), content_type="application/json"
        )


class TestingApiTests(TestCase):
    def setUp(self):
        self.developer = create_user("dev", UserProfile.DEVELOPER)
        self.client.force_login(self.developer)

    def test_developer_creates_and_administrator_sees_the_same_test(self):
        created = self.__post(reverse("testing:tests_api"), VALID)

        self.assertEqual(created.status_code, 201)
        self.client.force_login(create_user("admin", UserProfile.ADMINISTRATOR))
        listed = self.client.get(reverse("testing:tests_api")).json()["tests"]
        self.assertEqual(listed, [{"id": created.json()["test"]["id"], **VALID, "created_by": "dev"}])

    def test_updates_and_deletes_a_test(self):
        test = save_chat_test("Old")
        url = reverse("testing:test_api", args=[test.pk])

        updated = self.client.put(url, data=json.dumps(VALID), content_type="application/json")
        deleted = self.client.delete(url)

        self.assertEqual(updated.json()["test"]["name"], "Deadline")
        self.assertEqual(deleted.json(), {"id": test.pk, "deleted": True})
        self.assertFalse(ChatTest.objects.exists())

    def test_invalid_test_gets_400_and_unknown_test_gets_404(self):
        invalid = self.__post(reverse("testing:tests_api"), {**VALID, "question": " "})
        missing = self.client.delete(reverse("testing:test_api", args=[999]))

        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.json()["error"], "Question must not be empty.")
        self.assertEqual(missing.status_code, 404)

    def test_rejects_non_json_body(self):
        response = self.client.post(reverse("testing:tests_api"), data={"name": "x"})

        self.assertEqual(response.status_code, 415)

    def test_unsupported_method_gets_405(self):
        response = self.client.get(reverse("testing:run_api"))

        self.assertEqual(response.status_code, 405)

    @patch("testing.views.ChatTestRunner")
    def test_run_returns_runner_results_for_chosen_tests(self, runner_class):
        first, second = save_chat_test("A"), save_chat_test("B")
        runner_class.return_value.run.return_value = {"results": [], "passed": 0}

        response = self.__post(reverse("testing:run_api"), {"test_ids": [second.pk]})

        self.assertEqual(response.json(), {"results": [], "passed": 0})
        runner_class.return_value.run.assert_called_once_with([second])

    @patch("testing.views.ChatTestRunner")
    def test_run_with_unknown_id_gets_404_without_running(self, runner_class):
        response = self.__post(reverse("testing:run_api"), {"test_ids": [999]})

        self.assertEqual(response.status_code, 404)
        runner_class.return_value.run.assert_not_called()

    @patch("testing.views.ChatTestRunner")
    def test_run_hides_configuration_details(self, runner_class):
        runner_class.side_effect = AIModelConfigurationError("ANTHROPIC_API_KEY is not configured.")

        response = self.__post(reverse("testing:run_api"), {})

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("ANTHROPIC", response.json()["error"])

    def __post(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")
