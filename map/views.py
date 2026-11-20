# Routes chat map requests to the location service and returns JSON.
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from map.errors import ChatLocationNotFoundError
from map.services.chat_location_service import ChatLocationService


@require_GET
def chat_locations(request, conversation_id):
    """Return the places in one of the signed-in user's conversations as JSON."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication is required."}, status=401)
    try:
        return JsonResponse(ChatLocationService.locations_for(request.user, conversation_id))
    except ChatLocationNotFoundError:
        return JsonResponse({"error": "Conversation not found."}, status=404)
