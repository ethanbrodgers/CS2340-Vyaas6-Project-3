from django.urls import path

from todo import views

app_name = "todo"

urlpatterns = [
    path("", views.todo_page, name="page"),
    path("items/<uuid:item_id>/toggle/", views.toggle_item, name="toggle_item"),
    path("lists/<int:list_id>/delete/", views.delete_list, name="delete_list"),
]
