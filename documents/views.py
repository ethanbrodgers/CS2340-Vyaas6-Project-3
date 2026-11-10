# Routes requests for reference documents.
from django.http import Http404
from django.shortcuts import redirect, render

from documents.models import Document, TextDocument


def document_link(request, document_id):
    """Redirect to the page for a cited document, or 404 if the user can't see it."""
    document = _viewable_or_404(Document, document_id, request.user)
    return redirect(document.get_view_link())


def text_document_page(request, document_id):
    """Show the full text of a text document, or 404 if the user can't see it."""
    document = _viewable_or_404(TextDocument, document_id, request.user)
    return render(request, "documents/text_document.html", {"document": document})


def _viewable_or_404(document_class, document_id, user):
    try:
        return document_class.get_viewable(document_id, user)
    except document_class.DoesNotExist as error:
        raise Http404("Document not found.") from error
