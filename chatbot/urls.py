# Maps the chatbot API endpoints to the view logic.
from django.urls import path

from chatbot import views

app_name = "chatbot"

urlpatterns = [
    path("chat/", views.chat_page, name="page"),
    path("api/chat/", views.chat, name="chat"),
    path("api/conversations/", views.conversations, name="conversations"),
    path(
        "api/conversations/<int:conversation_id>/",
        views.conversation_history,
        name="conversation_history",
    ),
]