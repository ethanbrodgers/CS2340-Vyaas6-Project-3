from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from admin.forms import (
    DocumentFilterForm,
    DocumentUploadForm,
    KnowledgeBaseClearForm,
    PdfUploadForm,
    ResponseTargetForm,
    WebLinkForm,
)
from admin.models import ResponseTimeTarget
from admin.services.display_format import DisplayFormat
from admin.services.responsiveness_report_service import ResponsivenessReportService
from admin.services.time_window import InvalidTimeWindowError, PerformanceWindows, UsageWindows
from admin.services.usage_log_csv_exporter import UsageLogCsvExporter
from admin.services.usage_log_service import UsageLogService
from documents.errors import DocumentIngestionError, DocumentNotFoundError, KnowledgeBaseBusyError
from documents.services.document_management_service import DocumentManagementService
from documents.services.knowledge_base_service import KnowledgeBaseService
from documents.services.pdf_ingestion_service import PdfIngestionService
from documents.services.web_ingestion_service import WebIngestionService
from proj3.services.role_access_service import RoleAccessService


def __is_allowed(request, allowed_roles):
    return RoleAccessService().has_any_role(request.user, allowed_roles)


# Which context name and dialog choice each add-document form belongs to.
__FORM_SOURCES = {
    DocumentUploadForm: ("upload_form", "text"),
    PdfUploadForm: ("pdf_form", "pdf"),
    WebLinkForm: ("web_form", "web"),
}


def __database_context(request, rejected_form=None):
    filter_form = DocumentFilterForm(request.GET)
    filters = filter_form.filters()
    service = DocumentManagementService()
    context = {
        "documents": service.list_documents(filters),
        "document_total": service.count_documents(),
        "filter_form": filter_form,
        "filters": filters,
        "can_clear": __is_allowed(request, RoleAccessService.ADMINISTRATOR_ROLES),
        "clear_form": KnowledgeBaseClearForm(),
        "upload_form": DocumentUploadForm(),
        "pdf_form": PdfUploadForm(),
        "web_form": WebLinkForm(),
        "active_source": "text",
    }
    if rejected_form is not None:
        form_key, context["active_source"] = __FORM_SOURCES[type(rejected_form)]
        context[form_key] = rejected_form
    return context


def __log_context(request):
    window = UsageWindows.from_key(request.GET.get("range"))
    return {"usage_log": UsageLogService().usage_log(window), "windows": UsageWindows.CHOICES}


def __performance_context(request, target_form=None):
    window = PerformanceWindows.from_key(request.GET.get("days"))
    report = ResponsivenessReportService().report(window)
    return {
        "report": report,
        "windows": PerformanceWindows.CHOICES,
        "target_form": target_form or ResponseTargetForm.for_target_ms(report.target.response_ms),
    }


def __passage_phrase(row):
    passage_word = "passage" if row.passage_count == 1 else "passages"
    return f"{row.passage_count} {passage_word}"


def __render_page(request, template_name, allowed_roles, build_context=dict, status=200):
    if not __is_allowed(request, allowed_roles):
        return HttpResponseForbidden()
    try:
        context = build_context()
    except InvalidTimeWindowError as error:
        return HttpResponseBadRequest(str(error))
    return render(request, template_name, context, status=status)


def __csv_download(filename, write_rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    write_rows(response)
    return response


@login_required
def log_page(request):
    """Render the log page for Administrator-role accounts."""
    return __render_page(
        request,
        "admin/log.html",
        RoleAccessService.ADMINISTRATOR_ROLES,
        lambda: __log_context(request),
    )


@login_required
def log_entries(request):
    """Render the usage log entries so the log page can refresh them."""
    return __render_page(
        request,
        "admin/log.html#usage-log",
        RoleAccessService.ADMINISTRATOR_ROLES,
        lambda: __log_context(request),
    )


@login_required
def log_export(request):
    """Download the answered queries in the chosen time range as a CSV file."""
    if not __is_allowed(request, RoleAccessService.ADMINISTRATOR_ROLES):
        return HttpResponseForbidden()
    try:
        window = UsageWindows.from_key(request.GET.get("range"))
    except InvalidTimeWindowError as error:
        return HttpResponseBadRequest(str(error))
    queries = UsageLogService().queries(window)
    return __csv_download(
        f"usage-log-{window.key}.csv",
        lambda output: UsageLogCsvExporter().write(queries, output),
    )


@login_required
def performance_page(request):
    """Render the performance page for Administrator-role accounts."""
    return __render_page(
        request,
        "admin/performance.html",
        RoleAccessService.ADMINISTRATOR_ROLES,
        lambda: __performance_context(request),
    )


@login_required
def performance_summary(request):
    """Render the performance summary so the page can refresh it."""
    return __render_page(
        request,
        "admin/performance.html#summary",
        RoleAccessService.ADMINISTRATOR_ROLES,
        lambda: __performance_context(request),
    )


@login_required
@require_POST
def performance_target(request):
    """Save the response time target, or show the Performance page again with what went wrong."""
    if not __is_allowed(request, RoleAccessService.ADMINISTRATOR_ROLES):
        return HttpResponseForbidden()
    form = ResponseTargetForm(request.POST)
    if not form.is_valid():
        return __render_page(
            request,
            "admin/performance.html",
            RoleAccessService.ADMINISTRATOR_ROLES,
            lambda: __performance_context(request, form),
            status=400,
        )
    ResponseTimeTarget.save_ms(form.response_ms(), request.user)
    messages.success(request, f"Response time target set to {DisplayFormat.seconds(form.response_ms())}.")
    return redirect(__performance_url(request))


def __performance_url(request):
    try:
        key = PerformanceWindows.from_key(request.GET.get("days")).key
    except InvalidTimeWindowError:
        key = PerformanceWindows.DEFAULT_KEY
    return f"{reverse('admin_tools:performance')}?days={key}"


@login_required
def database_page(request):
    """Render the document management page for Administrator and Developer accounts."""
    return __render_page(
        request,
        "admin/database.html",
        RoleAccessService.DEVELOPER_ROLES,
        lambda: __database_context(request),
    )


def __add_document(request, build_form, add):
    if not __is_allowed(request, RoleAccessService.DEVELOPER_ROLES):
        return HttpResponseForbidden()
    form = build_form()
    if not form.is_valid():
        return render(request, "admin/database.html", __database_context(request, form), status=400)
    try:
        row = add(form)
    except DocumentIngestionError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"'{row.title}' was added and split into {__passage_phrase(row)}.")
    return redirect("admin_tools:database")


@login_required
@require_POST
def document_upload(request):
    """Add an uploaded text file or pasted text, or show the Database page again with what went wrong."""
    return __add_document(
        request,
        lambda: DocumentUploadForm(request.POST, request.FILES),
        lambda form: DocumentManagementService().add_text_document(**form.document_values()),
    )


@login_required
@require_POST
def document_upload_pdf(request):
    """Add an uploaded PDF, or show the Database page again with what went wrong."""
    return __add_document(
        request,
        lambda: PdfUploadForm(request.POST, request.FILES),
        lambda form: PdfIngestionService().add(**form.pdf_values()),
    )


@login_required
@require_POST
def document_add_weblink(request):
    """Add a web page by its address, or show the Database page again with what went wrong."""
    return __add_document(
        request,
        lambda: WebLinkForm(request.POST),
        lambda form: WebIngestionService().add(**form.link_values()),
    )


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
@require_POST
def knowledge_base_reload(request):
    """Download every web page document again and rebuild its passages, then report the outcome."""
    if not __is_allowed(request, RoleAccessService.DEVELOPER_ROLES):
        return HttpResponseForbidden()
    try:
        report = KnowledgeBaseService().reload_web_documents()
    except KnowledgeBaseBusyError as error:
        messages.error(request, str(error))
    else:
        __report_reload(request, report)
    return redirect("admin_tools:database")


def __report_reload(request, report):
    if report.total == 0:
        messages.info(request, report.summary())
    elif report.has_failures:
        messages.warning(request, report.summary())
    else:
        messages.success(request, report.summary())
    for failure in report.failures:
        messages.error(request, failure)


@login_required
@require_POST
def knowledge_base_clear(request):
    """Delete every reference document (Administrators only), then return to the Database page."""
    if not __is_allowed(request, RoleAccessService.ADMINISTRATOR_ROLES):
        return HttpResponseForbidden()
    if not KnowledgeBaseClearForm(request.POST).is_valid():
        messages.error(request, "The knowledge base was not cleared because the deletion was not confirmed.")
        return redirect("admin_tools:database")
    try:
        count = KnowledgeBaseService().clear()
    except KnowledgeBaseBusyError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"The knowledge base was cleared. {__document_phrase(count)} deleted.")
    return redirect("admin_tools:database")


def __document_phrase(count):
    return "1 document was" if count == 1 else f"{count} documents were"


@login_required
def config_page(request):
    """Render the configuration page for Administrator and Developer accounts."""
    return __render_page(request, "admin/config.html", RoleAccessService.DEVELOPER_ROLES)
