# Handles incoming chat requests and returns JSON responses for the chatbot API.
from django.http import JsonResponse
from django.shortcuts import render

from chatbot.errors import ChatNotFoundError, ChatValidationError
from chatbot.services.chat_request_parser import ChatRequestParser
from chatbot.services.chat_service import ChatService
from proj3.interfaces.ai_model_interface import AIModelConfigurationError, AIModelError


def chat_page(request):
    """Render the browser-based chat page."""
    return render(request, "chatbot/chat.html")


def chat(request):
    """Accept a chat message and return the assistant's response as JSON."""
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


def _get_session_key(request):
    if not request.user.is_authenticated and request.session.session_key is None:
        request.session.create()
    return request.session.session_key or ""