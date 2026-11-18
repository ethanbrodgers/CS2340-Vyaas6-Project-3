from pathlib import Path

from django import forms


class UploadFileRules:
    """The file types and size limit one upload form accepts, with the messages shown when a file breaks them."""

    def __init__(self, extensions, max_bytes, extension_hint):
        self.extensions = tuple(extensions)
        self.max_bytes = max_bytes
        self.__extension_hint = extension_hint

    @property
    def limit_label(self):
        """Return the size limit as shown to developers, such as "2 MB"."""
        return f"{self.max_bytes // (1024 * 1024)} MB"

    def check(self, upload):
        """Raise ValidationError if the file has the wrong extension or is too large."""
        if Path(upload.name).suffix.lower() not in self.extensions:
            raise forms.ValidationError(
                f"'{upload.name}' is not supported. Upload a {self.__extension_hint} file."
            )
        if upload.size > self.max_bytes:
            size_in_mb = upload.size / (1024 * 1024)
            raise forms.ValidationError(
                f"'{upload.name}' is {size_in_mb:.1f} MB. The limit is {self.limit_label}."
            )
