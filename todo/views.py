from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.models import UserProfile
from todo.errors import TodoNotFoundError
from todo.services.todo_note_service import TodoNoteService
from todo.services.todo_service import TodoService


def __is_user_role(request):
    profile = UserProfile.objects.get_or_create(user=request.user)[0]
    return profile.role == UserProfile.USER


@login_required
def todo_page(request):
    """Render the user's todo lists for User-role accounts."""
    if not __is_user_role(request):
        return HttpResponseForbidden()
    context = {"todo_lists": TodoService.lists_for(request.user)}
    return render(request, "todo/todo.html", context)


@login_required
@require_POST
def toggle_item(request, item_id):
    """Flip a task's done state and return the new state as JSON."""
    if not __is_user_role(request):
        return HttpResponseForbidden()
    try:
        item = TodoService().toggle_item(request.user, item_id)
    except TodoNotFoundError as error:
        return JsonResponse({"error": str(error)}, status=404)
    return JsonResponse({"complete": item.complete})


@login_required
@require_POST
def delete_list(request, list_id):
    """Delete one of the user's todo lists and return to the todo page."""
    if not __is_user_role(request):
        return HttpResponseForbidden()
    try:
        TodoService().delete_list(request.user, list_id)
    except TodoNotFoundError as error:
        messages.error(request, str(error))
    return redirect("todo:page")


@login_required
@require_GET
def chat_todo_lists(request, conversation_id):
    """Render the todo lists made from one of the user's chats, for the chat page's panel."""
    if not __is_user_role(request):
        return HttpResponseForbidden()
    try:
        todo_lists = TodoService().lists_for_chat(request.user, conversation_id)
    except TodoNotFoundError as error:
        raise Http404(str(error)) from error
    return render(request, "todo/_chat_todo_lists.html", {"todo_lists": todo_lists})


@login_required
@require_GET
def chat_todo_notes(request, conversation_id):
    """Return the todo footnotes for one of the user's chats as JSON."""
    if not __is_user_role(request):
        return JsonResponse({"error": "Only User accounts keep todo lists."}, status=403)
    try:
        return JsonResponse(TodoNoteService().notes_for(request.user, conversation_id))
    except TodoNotFoundError as error:
        return JsonResponse({"error": str(error)}, status=404)


@login_required
@require_http_methods(["DELETE"])
def list_api(request, list_id):
    """Delete one of the user's todo lists and return the outcome as JSON."""
    if not __is_user_role(request):
        return JsonResponse({"error": "Only User accounts keep todo lists."}, status=403)
    try:
        TodoService().delete_list(request.user, list_id)
    except TodoNotFoundError as error:
        return JsonResponse({"error": str(error)}, status=404)
    return JsonResponse({"id": list_id, "deleted": True})
