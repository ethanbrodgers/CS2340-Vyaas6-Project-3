from django.urls import path

from admin import views

app_name = "admin_tools"

urlpatterns = [
    path("log/", views.log_page, name="log"),
    path("log/entries/", views.log_entries, name="log_entries"),
    path("log/export/", views.log_export, name="log_export"),
    path("performance/", views.performance_page, name="performance"),
    path("performance/summary/", views.performance_summary, name="performance_summary"),
    path("performance/target/", views.performance_target, name="performance_target"),
    path("database/", views.database_page, name="database"),
    path("database/upload/", views.document_upload, name="document_upload"),
    path("database/upload-pdf/", views.document_upload_pdf, name="document_upload_pdf"),
    path("database/add-weblink/", views.document_add_weblink, name="document_add_weblink"),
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
    path("database/reload/", views.knowledge_base_reload, name="knowledge_base_reload"),
    path("database/clear/", views.knowledge_base_clear, name="knowledge_base_clear"),
    path("config/", views.config_page, name="config"),
]