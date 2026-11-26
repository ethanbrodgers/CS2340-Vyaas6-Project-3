# Routes the Testing pages and the JSON API that stores and runs chatbot tests.
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods, require_POST

from proj3.interfaces.ai_model_interface import AIModelConfigurationError
from proj3.services.json_request_reader import JsonRequestReader
from proj3.services.role_access_service import RoleAccessService
from testing.errors import (
    ChatTestGenerationError,
    ChatTestNotFoundError,
    ChatTestValidationError,
)
from testing.services.chat_test_runner import ChatTestRunner
from testing.services.chat_test_service import ChatTestService
from testing.services.draft_answer_service import DraftAnswerService


def __is_developer(request):
    return RoleAccessService().has_any_role(request.user, RoleAccessService.DEVELOPER_ROLES)


def __render_testing_page(request, template_name):
    if not __is_developer(request):
        return HttpResponseForbidden()
    return render(request, template_name)


def __developer_json_api(view):
    """Allow only Administrator and Developer accounts, and turn known errors into JSON."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Authentication is required."}, status=401)
        if not __is_developer(request):
            return JsonResponse({"error": "You do not have access to testing."}, status=403)
        try:
            return view(request, *args, **kwargs)
        except ChatTestValidationError as error:
            return JsonResponse({"error": str(error)}, status=error.status)
        except ChatTestNotFoundError as error:
            return JsonResponse({"error": str(error)}, status=404)
        except ChatTestGenerationError as error:
            return JsonResponse({"error": str(error)}, status=502)
        except AIModelConfigurationError:
            return JsonResponse({"error": "The assistant is not available right now."}, status=503)

    return wrapper


def __read_json(request):
    return JsonRequestReader(ChatTestValidationError).read(request)


@login_required
def test_base(request):
    """Render the Testing page for Administrator and Developer accounts."""
    return __render_testing_page(request, "testing/testing.html")


@require_http_methods(["GET", "POST"])
@__developer_json_api
def tests_api(request):
    """List every stored test, or create one from a JSON body."""
    if request.method == "POST":
        test = ChatTestService().create(__read_json(request), request.user)
        return JsonResponse({"test": test.as_dict()}, status=201)
    return JsonResponse({"tests": ChatTestService().list_tests()})


@require_http_methods(["PUT", "DELETE"])
@__developer_json_api
def test_api(request, test_id):
    """Replace or delete one stored test."""
    if request.method == "DELETE":
        ChatTestService().delete(test_id)
        return JsonResponse({"id": test_id, "deleted": True})
    test = ChatTestService().update(test_id, __read_json(request))
    return JsonResponse({"test": test.as_dict()})


@require_POST
@__developer_json_api
def run_api(request):
    """Run the tests named in `test_ids`, or all tests, and return each result."""
    tests = ChatTestService().tests_to_run(__read_json(request))
    return JsonResponse(ChatTestRunner().run(tests))


@require_POST
@__developer_json_api
def draft_answer_api(request):
    """Return the chatbot's answer to `question`, as a starting point for a test's ideal answer."""
    answer = DraftAnswerService().draft(__read_json(request))
    return JsonResponse({"answer": answer})
