from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import render

from accounts.models import UserProfile


@login_required
def todo_page(request):
    """Render the empty Todo page for User-role accounts."""
    profile = UserProfile.objects.get_or_create(user=request.user)[0]
    if profile.role != UserProfile.USER:
        return HttpResponseForbidden()
    return render(request, "todo/todo.html")