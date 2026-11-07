from django.urls import path

from testing import views

app_name = "testing"

urlpatterns = [
    path("", views.test_base, name="base"),
    path("edit/", views.edit_page, name="edit"),
    path("run/", views.run_page, name="run"),
]