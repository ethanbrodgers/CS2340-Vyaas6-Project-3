from django.urls import path

from todo import views

app_name = "todo"

urlpatterns = [
    path("", views.todo_page, name="page"),
    path("items/<uuid:item_id>/toggle/", views.toggle_item, name="toggle_item"),
    path("lists/<int:list_id>/delete/", views.delete_list, name="delete_list"),
    path("api/lists/<int:list_id>/", views.list_api, name="list_api"),
    path(
        "conversations/<int:conversation_id>/lists/",
        views.chat_todo_lists,
        name="chat_lists",
    ),
    path(
        "conversations/<int:conversation_id>/notes/",
        views.chat_todo_notes,
        name="chat_notes",
    ),
]
