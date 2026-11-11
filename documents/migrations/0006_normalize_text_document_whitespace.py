from django.db import migrations

from documents.services.text_normalizer import TextNormalizer


def normalize_existing_text(apps, schema_editor):
    """Apply the same whitespace cleanup that TextDocument.save now does to rows saved before it."""
    text_document = apps.get_model("documents", "TextDocument")
    normalizer = TextNormalizer()
    for document in text_document.objects.only("text").iterator():
        normalized = normalizer.normalize(document.text)
        if normalized != document.text:
            document.text = normalized
            document.save(update_fields=["text"])


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0005_document_created_at"),
    ]

    operations = [
        # The original whitespace cannot be restored, so reversing this step leaves text as it is.
        migrations.RunPython(normalize_existing_text, migrations.RunPython.noop),
    ]
