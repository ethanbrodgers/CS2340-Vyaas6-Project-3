from django.contrib import admin

from documents.models import Document, Fragment, TextDocument

admin.site.register(Document)
admin.site.register(TextDocument)
admin.site.register(Fragment)
