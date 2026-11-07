# Handles incoming chat requests and returns JSON responses for the chatbot API.
import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from chatbot.errors import ChatNotFoundError, ChatValidationError
from chatbot.services.chat_request_parser import ChatRequestParser
from chatbot.services.chat_service import ChatService
from proj3.interfaces.ai_model_interface import AIModelConfigurationError, AIModelError


@login_required
def chat_page(request):
    """Render the browser-based chat page."""
    return render(request, "chatbot/chat.html")


def chat(request):
    """Accept a chat message and return the assistant's response as JSON."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication is required."}, status=401)
    if request.method != "POST":
        return JsonResponse({"error": "Only POST requests are supported."}, status=405)
    try:
        message, conversation_id = ChatRequestParser().parse(request)
        reply = ChatService().send_message(
            message,
            conversation_id=conversation_id,
            user=request.user,
            session_key=_get_session_key(request),
        )
    except ChatValidationError as error:
        return JsonResponse({"error": str(error)}, status=error.status)
    except ChatNotFoundError:
        return JsonResponse({"error": "Conversation not found."}, status=404)
    except AIModelConfigurationError:
        return JsonResponse({"error": "The assistant is not available right now."}, status=503)
    except AIModelError:
        return JsonResponse({"error": "The assistant could not generate a response."}, status=502)
    return JsonResponse(
        {
            "conversation_id": reply.chat_id,
            "message": {"role": reply.role, "content": reply.content},
        }
    )


@require_GET
def conversations(request):
    """Return the signed-in user's conversations as JSON."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication is required."}, status=401)
    return JsonResponse({"conversations": ChatService().list_conversations(request.user)})


@require_GET
def conversation_history(request, conversation_id):
    """Return a conversation's messages when it belongs to the signed-in user."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication is required."}, status=401)
    try:
        messages = ChatService().get_conversation_history(request.user, conversation_id)
    except ChatNotFoundError:
        return JsonResponse({"error": "Conversation not found."}, status=404)
    return JsonResponse({"conversation_id": conversation_id, "messages": messages})


def _get_session_key(request):
    if not request.user.is_authenticated and request.session.session_key is None:
        request.session.create()
    return request.session.session_key or ""