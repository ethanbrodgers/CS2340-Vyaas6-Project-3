# Handles incoming chat requests and returns JSON responses for the chatbot API.
import json

from django.http import JsonResponse
from django.shortcuts import render

from chatbot.services.chat_service import ChatNotFoundError, ChatService
from proj3.interfaces.ai_model_interface import AIModelConfigurationError, AIModelError


def chat_page(request):
    """Render the browser-based chat page."""
    return render(request, "chatbot/chat.html")


def chat(request):
    """Accept a chat message and return the assistant's response as JSON."""
    if request.method != "POST":
        return JsonResponse({"error": "Only POST requests are supported."}, status=405)
    if request.content_type != "application/json":
        return JsonResponse({"error": "Content-Type must be application/json."}, status=415)
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Request body must contain valid JSON."}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({"error": "Request body must be a JSON object."}, status=400)
    conversation_id = payload.get("conversation_id")
    if conversation_id is not None and (
        isinstance(conversation_id, bool)
        or not isinstance(conversation_id, int)
        or conversation_id < 1
    ):
        return JsonResponse({"error": "conversation_id must be a positive integer."}, status=400)
    session_key = _get_session_key(request)
    try:
        reply = ChatService().send_message(
            payload.get("message"),
            conversation_id=conversation_id,
            user=request.user,
            session_key=session_key,
        )
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    except ChatNotFoundError:
        return JsonResponse({"error": "Conversation not found."}, status=404)
    except AIModelConfigurationError as error:
        return JsonResponse({"error": str(error)}, status=503)
    except AIModelError:
        return JsonResponse({"error": "The assistant could not generate a response."}, status=502)
    return JsonResponse(
        {
            "conversation_id": reply.chat_id,
            "message": {"role": reply.role, "content": reply.content},
        }
    )


def _get_session_key(request):
    if not request.user.is_authenticated and request.session.session_key is None:
        request.session.create()
    return request.session.session_key or ""