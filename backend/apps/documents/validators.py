import re
from pathlib import Path

from django.conf import settings

ALLOWED_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
}
TEXT_EXTENSIONS = {".txt", ".md", ".markdown"}


class UploadValidationError(Exception):
    """Raised with a user-safe message when an upload is rejected."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def _safe_name(filename: str) -> str:
    name = Path(filename or "document").name
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "document"
    if len(safe) > 120:
        stem, dot, extension = safe.rpartition(".")
        safe = f"{stem[:110]}.{extension}" if dot else safe[:120]
    return safe


def sniff_mime_type(head: bytes) -> str:
    """Best-effort MIME detection from content, not from the file extension."""
    if not head:
        return "inode/x-empty"
    try:
        import magic

        return magic.from_buffer(head, mime=True)
    except Exception:  # pragma: no cover - libmagic missing/broken
        return "application/octet-stream"


def validate_upload(file) -> str:
    """Validate an UploadedFile and return the canonical MIME type.

    Two independent checks are intentional:
      1. The extension decides which parser will handle the file.
      2. The magic bytes prevent a renamed executable/archive from reaching
         that parser. Extensions are user-controlled; content is not.
    """
    filename = file.name or ""
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise UploadValidationError(f"Unsupported file type. Allowed extensions: {allowed}.")

    if file.size == 0:
        raise UploadValidationError("The file is empty.")

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if file.size > max_bytes:
        raise UploadValidationError(
            f"File is too large. Maximum size is {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    head = file.read(4096)
    file.seek(0)
    detected = sniff_mime_type(head)

    if extension == ".pdf":
        if not head.startswith(b"%PDF-"):
            raise UploadValidationError("This file is not a valid PDF (missing PDF signature).")
        return "application/pdf"

    # Text formats: must be UTF-8, must not contain binary control bytes, and
    # must not actually be a different binary format with a .txt/.md extension.
    if b"\x00" in head:
        raise UploadValidationError("This file contains binary data and is not plain text.")
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UploadValidationError("Text files must be UTF-8 encoded.") from exc

    if detected.startswith(("image/", "audio/", "video/", "font/")) or detected in {
        "application/pdf",
        "application/zip",
        "application/x-7z-compressed",
        "application/x-rar",
        "application/x-executable",
    }:
        raise UploadValidationError("File content does not match a supported text format.")

    return ALLOWED_EXTENSIONS[extension]
