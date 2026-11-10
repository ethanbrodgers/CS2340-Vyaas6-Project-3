from django.urls import path

from admin import views

app_name = "admin_tools"

urlpatterns = [
    path("log/", views.log_page, name="log"),
    path("log/entries/", views.log_entries, name="log_entries"),
    path("performance/", views.performance_page, name="performance"),
    path("database/", views.database_page, name="database"),
    path("database/upload/", views.document_upload, name="document_upload"),
    path(
        "database/<int:document_id>/reindex/",
        views.document_reindex,
        name="document_reindex",
    ),
    path(
        "database/<int:document_id>/delete/",
        views.document_delete,
        name="document_delete",
    ),
    path("config/", views.config_page, name="config"),
]