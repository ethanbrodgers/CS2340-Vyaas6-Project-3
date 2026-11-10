# Maps reference document routes to their views.
from django.urls import path

from documents import views

app_name = "documents"

urlpatterns = [
    path("<int:document_id>/view/", views.document_link, name="view"),
    path("<int:document_id>/text/", views.text_document_page, name="text"),
]
