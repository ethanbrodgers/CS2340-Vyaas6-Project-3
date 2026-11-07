from django.urls import path

from user import views

app_name = "user"

urlpatterns = [
    path("", views.todo_page, name="todo"),
]