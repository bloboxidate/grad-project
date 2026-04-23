"""
Centralised file-upload validation used by every endpoint that accepts a
user-supplied file. Enforces:

- Maximum size (default 15 MB, override with ``MAX_UPLOAD_SIZE_MB`` env var)
- Allowed extensions: .pdf, .docx, .txt (the three formats the extractor supports)
- Allowed MIME types (best-effort — browsers are inconsistent, so the extension
  check is the authoritative signal and MIME is only a secondary sanity check)

On violation, raises ``fastapi.HTTPException`` with a descriptive 400 / 413.
"""
from __future__ import annotations

import os
from pathlib import PurePosixPath

from fastapi import HTTPException, UploadFile, status


DEFAULT_MAX_UPLOAD_MB = 15
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_SIZE_MB", str(DEFAULT_MAX_UPLOAD_MB))) * 1024 * 1024

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

# MIME types considered acceptable for each allowed extension. We accept the
# common variants browsers and OSes actually send. ``application/octet-stream``
# is tolerated because some clients fall back to it when they can't detect the
# real type — the extension + magic-byte checks downstream still protect us.
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",  # legacy clients still send this for .docx
    "text/plain",
    "application/octet-stream",
    "",  # some clients omit it entirely
}


# Extension.
def _extension(filename: str | None) -> str:
    if not filename:
        return ""
    return PurePosixPath(filename.replace("\\", "/")).suffix.lower()


# Validate upload.
def validate_upload(upload: UploadFile, *, max_bytes: int | None = None) -> None:
    """
    Validate extension + MIME of an ``UploadFile``. Must be called before reading
    the file.

    Size cannot be checked cheaply before reading (FastAPI does not expose the
    Content-Length in a portable way on multipart uploads), so callers should
    still call :func:`enforce_size_limit` after reading the bytes.
    """
    filename = (upload.filename or "").strip()
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No file name provided.",
        )

    ext = _extension(filename)
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext or 'unknown'}'. Allowed: {allowed}.",
        )

    content_type = (upload.content_type or "").lower()
    if content_type and content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type '{content_type}'. Upload a PDF, DOCX, or TXT file.",
        )


# Enforce size limit.
def enforce_size_limit(content: bytes, *, max_bytes: int | None = None) -> None:
    """Raise 413 if the uploaded payload exceeds the configured size cap."""
    limit = max_bytes if max_bytes is not None else MAX_UPLOAD_BYTES
    if len(content) > limit:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"File is too large ({len(content) // 1024} KB). "
                f"Maximum allowed is {limit // (1024 * 1024)} MB."
            ),
        )

