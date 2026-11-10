from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from admin.forms import DocumentUploadForm
from admin.services.usage_log_service import UsageLogService
from documents.errors import DocumentIngestionError, DocumentNotFoundError
from documents.services.document_management_service import DocumentManagementService
from proj3.services.role_access_service import RoleAccessService


def __is_allowed(request, allowed_roles):
    return RoleAccessService().has_any_role(request.user, allowed_roles)


def __database_context(upload_form=None):
    return {
        "documents": DocumentManagementService().list_documents(),
        "upload_form": upload_form or DocumentUploadForm(),
    }


def __log_context():
    return {"usage_log": UsageLogService().summaries()}


def __passage_phrase(row):
    passage_word = "passage" if row.passage_count == 1 else "passages"
    return f"{row.passage_count} {passage_word}"


def __render_page(request, template_name, allowed_roles, build_context=dict):
    if not __is_allowed(request, allowed_roles):
        return HttpResponseForbidden()
    return render(request, template_name, build_context())


@login_required
def log_page(request):
    """Render the log page for Administrator-role accounts."""
    return __render_page(
        request, "admin/log.html", RoleAccessService.ADMINISTRATOR_ROLES, __log_context
    )


@login_required
def log_entries(request):
    """Render the usage log entries so the log page can refresh them."""
    return __render_page(
        request, "admin/_usage_list.html", RoleAccessService.ADMINISTRATOR_ROLES, __log_context
    )


@login_required
def performance_page(request):
    """Render the performance page for Administrator-role accounts."""
    return __render_page(
        request,
        "admin/performance.html",
        RoleAccessService.ADMINISTRATOR_ROLES,
    )


@login_required
def database_page(request):
    """Render the document management page for Administrator and Developer accounts."""
    return __render_page(
        request,
        "admin/database.html",
        RoleAccessService.DEVELOPER_ROLES,
        __database_context,
    )


@login_required
@require_POST
def document_upload(request):
    """Add an uploaded document, or show the Database page again with what went wrong."""
    if not __is_allowed(request, RoleAccessService.DEVELOPER_ROLES):
        return HttpResponseForbidden()
    form = DocumentUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        return render(request, "admin/database.html", __database_context(form), status=400)
    try:
        row = DocumentManagementService().add_text_document(**form.document_values())
    except DocumentIngestionError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"'{row.title}' was added and split into {__passage_phrase(row)}.")
    return redirect("admin_tools:database")


@login_required
@require_POST
def document_reindex(request, document_id):
    """Rebuild a document's passages, then return to the Database page with the outcome."""
    if not __is_allowed(request, RoleAccessService.DEVELOPER_ROLES):
        return HttpResponseForbidden()
    try:
        row = DocumentManagementService().reindex_document(document_id)
    except (DocumentNotFoundError, DocumentIngestionError) as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"'{row.title}' was re-indexed into {__passage_phrase(row)}.")
    return redirect("admin_tools:database")


@login_required
@require_POST
def document_delete(request, document_id):
    """Delete a document, then return to the Database page with the outcome."""
    if not __is_allowed(request, RoleAccessService.DEVELOPER_ROLES):
        return HttpResponseForbidden()
    try:
        title = DocumentManagementService().delete_document(document_id)
    except DocumentNotFoundError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"'{title}' was deleted.")
    return redirect("admin_tools:database")


@login_required
def config_page(request):
    """Render the configuration page for Administrator and Developer accounts."""
    return __render_page(request, "admin/config.html", RoleAccessService.DEVELOPER_ROLES)
