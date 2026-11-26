from django.urls import path

from testing import views

app_name = "testing"

urlpatterns = [
    path("", views.test_base, name="base"),
    path("api/tests/", views.tests_api, name="tests_api"),
    path("api/tests/<int:test_id>/", views.test_api, name="test_api"),
    path("api/run/", views.run_api, name="run_api"),
    path("api/draft-answer/", views.draft_answer_api, name="draft_answer_api"),
]
