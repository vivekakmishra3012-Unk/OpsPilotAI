"""Strict upload validation: extension allowlist, magic bytes, size limit, SHA-256."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

_BINARY_REJECT_SIGNATURES = (
    b"MZ",          # Windows PE / .exe / .dll
    b"\x7fELF",     # Linux ELF executable
    b"\xca\xfe\xba\xbe",  # Mach-O / Java class
)


class FileValidationError(ValueError):
    """Raised when an uploaded file fails security or format validation."""


@dataclass(frozen=True)
class ValidatedUpload:
    file_name: str
    file_ext: str
    mime_type: str
    size_bytes: int
    sha256: str


def sanitize_filename(raw_name: str) -> str:
    """Strip directory segments and unsafe characters from user-supplied filename."""
    name = Path(raw_name.replace("\\", "/")).name.strip()
    if not name or name in {".", ".."}:
        raise FileValidationError("Invalid filename.")
    return name[:280]


def validate_upload(
    filename: str,
    content: bytes,
    *,
    max_size_bytes: int = 25 * 1024 * 1024,
) -> ValidatedUpload:
    """Validate file extension, emptiness, size limit, and magic-byte integrity."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise FileValidationError(f"Unsupported file format '{ext or 'none'}'. Allowed: {allowed}.")

    size = len(content)
    if size == 0:
        raise FileValidationError("Uploaded file is empty (0 bytes).")
    if size > max_size_bytes:
        max_mb = round(max_size_bytes / (1024 * 1024), 1)
        raise FileValidationError(f"File exceeds maximum allowed size of {max_mb} MB.")

    # Reject executable signatures regardless of claimed extension
    if any(content.startswith(sig) for sig in _BINARY_REJECT_SIGNATURES):
        raise FileValidationError("Executable binary content is not allowed.")

    # Format-specific magic byte checks
    if ext == ".pdf" and not content.lstrip().startswith(b"%PDF-"):
        raise FileValidationError("File content does not match a valid PDF header (%PDF-).")

    if ext in {".docx", ".xlsx"} and not content.startswith(b"PK\x03\x04"):
        raise FileValidationError(f"File content does not match a valid Office Open XML {ext}.")

    if ext in {".txt", ".csv"}:
        if b"\x00" in content[:4096]:
            raise FileValidationError(f"Binary null bytes detected in text file ({ext}).")
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                content.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise FileValidationError("Text file could not be decoded safely.") from exc

    digest = hashlib.sha256(content).hexdigest()
    return ValidatedUpload(
        file_name=safe_name,
        file_ext=ext.lstrip("."),
        mime_type=ALLOWED_EXTENSIONS[ext],
        size_bytes=size,
        sha256=digest,
    )
