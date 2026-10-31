from documents.models import TextDocument


def save_text_document(title, text, **fields):
    """Save a text document with the given raw text."""
    return TextDocument.objects.create(title=title, text=text, **fields)
