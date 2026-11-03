# Maps the chatbot API endpoints to the view logic.
from django.urls import path

from chatbot import views

app_name = "chatbot"

urlpatterns = [
    path("", views.chat_page, name="page"),
    path("api/chat/", views.chat, name="chat"),
]