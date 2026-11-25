from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from django import forms

from admin.services.upload_file_rules import UploadFileRules
from documents.services.document_filters import DocumentFilters


class DocumentTitleField:
    """Builds the optional Title field shared by the add-document forms."""

    MAX_LENGTH = 255

    @classmethod
    def create(cls, help_text):
        """Return an optional title field with the shared length limit and message."""
        return forms.CharField(
            label="Title",
            required=False,
            max_length=cls.MAX_LENGTH,
            help_text=help_text,
            error_messages={"max_length": "Title must be 255 characters or fewer."},
            widget=forms.TextInput(attrs={"class": "form-control"}),
        )


class DocumentUploadForm(forms.Form):
    """Validate a document added from a file or pasted text, and turn it into a title and text."""

    ALLOWED_EXTENSIONS = (".txt", ".md")
    MAX_FILE_BYTES = 2 * 1024 * 1024
    MAX_PASTED_CHARACTERS = 500_000
    MAX_TITLE_LENGTH = DocumentTitleField.MAX_LENGTH
    FILE_RULES = UploadFileRules(ALLOWED_EXTENSIONS, MAX_FILE_BYTES, ".txt or .md")

    file = forms.FileField(
        label="File",
        required=False,
        help_text="Plain text (.txt) or Markdown (.md), up to 2 MB.",
        error_messages={"empty": "The document has no text to add."},
        widget=forms.FileInput(attrs={"class": "form-control-file", "accept": ".txt,.md"}),
    )
    pasted_text = forms.CharField(
        label="Or paste text",
        required=False,
        strip=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 6}),
    )
    title = DocumentTitleField.create(
        "Required for pasted text. For a file, leave blank to use the file name."
    )

    def clean_file(self):
        """Reject files that are the wrong type, too large, unreadable, or empty."""
        upload = self.cleaned_data.get("file")
        if upload:
            self.FILE_RULES.check(upload)
            self.cleaned_data["file_text"] = self.__read_text(upload)
        return upload

    def clean_pasted_text(self):
        """Reject pasted text that is longer than the limit."""
        text = self.cleaned_data.get("pasted_text", "")
        if len(text) > self.MAX_PASTED_CHARACTERS:
            raise forms.ValidationError(
                f"Pasted text is {len(text):,} characters. The limit is 500,000 characters."
            )
        return text

    def clean(self):
        """Require exactly one source, and a title and real text when text is pasted."""
        cleaned_data = super().clean()
        has_file = "file" in self.files
        has_text = bool(self.data.get("pasted_text", ""))
        if has_file == has_text:
            self.__add_source_error(has_file)
        elif has_text:
            self.__check_pasted_document(cleaned_data)
        return cleaned_data

    def document_values(self):
        """Return the title and text for the validated document."""
        return {
            "title": self.__title(),
            "text": self.cleaned_data.get("file_text") or self.cleaned_data["pasted_text"],
        }

    def __add_source_error(self, has_both):
        if has_both:
            self.add_error(None, "Upload a file or paste text, not both.")
        else:
            self.add_error(None, "Choose a file or paste text to upload.")

    def __check_pasted_document(self, cleaned_data):
        if "pasted_text" in cleaned_data and not cleaned_data["pasted_text"].strip():
            self.add_error("pasted_text", "The document has no text to add.")
        if "title" in cleaned_data and not cleaned_data["title"]:
            self.add_error("title", "Enter a title for pasted text.")

    def __title(self):
        upload = self.cleaned_data.get("file")
        if self.cleaned_data["title"] or not upload:
            return self.cleaned_data["title"]
        return Path(upload.name).stem[: self.MAX_TITLE_LENGTH]

    @staticmethod
    def __read_text(upload):
        try:
            text = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise forms.ValidationError(
                f"'{upload.name}' could not be read as text. Save it as UTF-8 and try again."
            ) from error
        if not text.strip():
            raise forms.ValidationError("The document has no text to add.")
        return text


class PdfUploadForm(forms.Form):
    """Validate an uploaded PDF and return its name, contents, and optional title."""

    prefix = "pdf"
    FILE_RULES = UploadFileRules((".pdf",), 10 * 1024 * 1024, ".pdf")
    # The PDF format requires this marker near the start of the file.
    __PDF_MARKER = b"%PDF-"
    __MARKER_SEARCH_BYTES = 1024

    file = forms.FileField(
        label="PDF file",
        help_text="PDF (.pdf) files only, up to 10 MB. Scanned PDFs without a text layer cannot be read.",
        error_messages={
            "required": "Choose a PDF file to upload.",
            "empty": "The PDF file is empty.",
        },
        widget=forms.FileInput(
            attrs={"class": "form-control-file", "accept": ".pdf,application/pdf"}
        ),
    )
    title = DocumentTitleField.create("Leave blank to use the file name.")

    def clean_file(self):
        """Reject files that are not PDFs or are too large, and keep the contents of valid ones."""
        upload = self.cleaned_data["file"]
        self.FILE_RULES.check(upload)
        data = upload.read()
        if self.__PDF_MARKER not in data[: self.__MARKER_SEARCH_BYTES]:
            raise forms.ValidationError(
                f"'{upload.name}' is not a valid PDF file. Check that it opens in a PDF viewer."
            )
        self.cleaned_data["file_bytes"] = data
        return upload

    def pdf_values(self):
        """Return the file name, contents, and typed title for the validated PDF."""
        return {
            "filename": self.cleaned_data["file"].name,
            "data": self.cleaned_data["file_bytes"],
            "title": self.cleaned_data["title"],
        }


class WebLinkForm(forms.Form):
    """Validate a web page address and optional title."""

    prefix = "web"
    ALLOWED_SCHEMES = ("http", "https")
    MAX_URL_LENGTH = 2048

    url = forms.URLField(
        label="Web address",
        max_length=MAX_URL_LENGTH,
        assume_scheme="https",
        help_text="A public web page, starting with http:// or https://.",
        error_messages={
            "required": "Enter a web address.",
            "invalid": "Enter a full web address, such as https://www.fema.gov/assistance.",
            "max_length": "The web address must be 2,048 characters or fewer.",
        },
        widget=forms.URLInput(
            attrs={"class": "form-control", "placeholder": "https://", "inputmode": "url"}
        ),
    )
    title = DocumentTitleField.create("Leave blank to use the page's own title.")

    def clean_url(self):
        """Allow only http and https addresses without a user name or password."""
        url = self.cleaned_data["url"]
        parts = urlsplit(url)
        if parts.scheme.lower() not in self.ALLOWED_SCHEMES:
            raise forms.ValidationError("Only http:// and https:// addresses can be added.")
        if parts.username or parts.password:
            raise forms.ValidationError("Remove the user name and password from the address.")
        self.__check_port(parts)
        return url

    @staticmethod
    def __check_port(parts):
        try:
            parts.port
        except ValueError as error:
            raise forms.ValidationError("The address has an invalid port number.") from error

    def link_values(self):
        """Return the address and typed title for the validated web page."""
        return {"url": self.cleaned_data["url"], "title": self.cleaned_data["title"]}


class DocumentFilterForm(forms.Form):
    """Read the search text, type, and status chosen on the Database page."""

    MAX_QUERY_LENGTH = 200

    q = forms.CharField(
        label="Search documents",
        required=False,
        max_length=MAX_QUERY_LENGTH,
        error_messages={"max_length": "Search text must be 200 characters or fewer."},
        widget=forms.TextInput(attrs={
            "type": "search",
            "class": "form-control",
            "placeholder": "Search by title, file name, or web address",
            "maxlength": MAX_QUERY_LENGTH,
        }),
    )
    type = forms.ChoiceField(
        label="Type",
        required=False,
        choices=(("", "All types"), *DocumentFilters.TYPE_CHOICES),
        widget=forms.Select(attrs={"class": "custom-select", "data-auto-submit": ""}),
    )
    status = forms.ChoiceField(
        label="Status",
        required=False,
        choices=(("", "Any status"), *DocumentFilters.STATUS_CHOICES),
        widget=forms.Select(attrs={"class": "custom-select", "data-auto-submit": ""}),
    )

    def filters(self):
        """Return the chosen filters, or no filters when a value is not valid."""
        if not self.is_valid():
            return DocumentFilters()
        return DocumentFilters(
            query=self.cleaned_data["q"].strip(),
            type_key=self.cleaned_data["type"],
            status_key=self.cleaned_data["status"],
        )


class KnowledgeBaseClearForm(forms.Form):
    """Require an Administrator to confirm before every document is deleted."""

    confirm = forms.BooleanField(
        label="I understand that every document will be permanently deleted.",
        error_messages={"required": "Tick the confirmation box to clear the knowledge base."},
        widget=forms.CheckboxInput(attrs={"class": "form-check-input", "required": True}),
    )


class ResponseTargetForm(forms.Form):
    """Validate the response time goal an administrator enters, in seconds."""

    MIN_SECONDS = Decimal("0.5")
    MAX_SECONDS = Decimal("120")

    response_seconds = forms.DecimalField(
        label="Response time target (seconds)",
        min_value=MIN_SECONDS,
        max_value=MAX_SECONDS,
        decimal_places=1,
        help_text="Answers slower than this count against the response time requirement.",
        error_messages={
            "required": "Enter a response time target.",
            "invalid": "Enter the target as a number of seconds, such as 8 or 7.5.",
            "min_value": "The target must be at least 0.5 seconds.",
            "max_value": "The target can be at most 120 seconds.",
            "max_decimal_places": "Use at most one decimal place, such as 7.5.",
        },
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.1", "min": "0.5", "max": "120"}),
    )

    @classmethod
    def for_target_ms(cls, response_ms):
        """Return an unbound form showing the current target in seconds."""
        return cls(initial={"response_seconds": Decimal(response_ms) / 1000})

    def response_ms(self):
        """Return the validated target in whole milliseconds."""
        return int(self.cleaned_data["response_seconds"] * 1000)
