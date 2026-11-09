from django.contrib import admin

from documents.models import Document, Fragment, TextDocument, MemoryDocument

admin.site.register(Document)
admin.site.register(TextDocument)
admin.site.register(MemoryDocument)
admin.site.register(Fragment)
