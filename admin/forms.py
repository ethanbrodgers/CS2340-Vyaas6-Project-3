from decimal import Decimal
from pathlib import Path

from django import forms


class DocumentUploadForm(forms.Form):
    """Validate a document added from a file or pasted text, and turn it into a title and text."""

    ALLOWED_EXTENSIONS = (".txt", ".md")
    MAX_FILE_BYTES = 2 * 1024 * 1024
    MAX_PASTED_CHARACTERS = 500_000
    MAX_TITLE_LENGTH = 255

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
    title = forms.CharField(
        label="Title",
        required=False,
        max_length=MAX_TITLE_LENGTH,
        help_text="Required for pasted text. For a file, leave blank to use the file name.",
        error_messages={"max_length": "Title must be 255 characters or fewer."},
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    citable = forms.BooleanField(
        label="Chatbot can cite this",
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    def clean_file(self):
        """Reject files that are the wrong type, too large, unreadable, or empty."""
        upload = self.cleaned_data.get("file")
        if upload:
            self.__check_extension(upload)
            self.__check_size(upload)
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
        """Return the title, text, and citable values for the validated document."""
        return {
            "title": self.__title(),
            "text": self.cleaned_data.get("file_text") or self.cleaned_data["pasted_text"],
            "citable": self.cleaned_data["citable"],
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

    def __check_extension(self, upload):
        if Path(upload.name).suffix.lower() not in self.ALLOWED_EXTENSIONS:
            raise forms.ValidationError(
                f"'{upload.name}' is not supported. Upload a .txt or .md file."
            )

    def __check_size(self, upload):
        if upload.size > self.MAX_FILE_BYTES:
            size_in_mb = upload.size / (1024 * 1024)
            raise forms.ValidationError(
                f"'{upload.name}' is {size_in_mb:.1f} MB. The limit is 2 MB."
            )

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
