# Routes requests for reference documents.
from django.http import Http404
from django.shortcuts import redirect

from documents.models import Document


def document_link(request, document_id):
    """Redirect to the page for a cited document, or 404 if the user can't see it."""
    try:
        document = Document.get_viewable(document_id, request.user)
    except Document.DoesNotExist as error:
        raise Http404("Document not found.") from error
    return redirect(document.get_view_link())
