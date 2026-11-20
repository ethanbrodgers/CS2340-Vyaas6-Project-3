# Maps the chat map endpoints to their views.
from django.urls import path

from map import views

app_name = "map"

urlpatterns = [
    path(
        "conversations/<int:conversation_id>/locations/",
        views.chat_locations,
        name="locations",
    ),
]
