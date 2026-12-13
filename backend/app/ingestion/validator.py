from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from app.core.config import get_settings

ALLOWED_MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}

MAX_IMAGE_PIXELS = 50_000_000  # Decompression bomb guard


@dataclass
class ValidatedUpload:
    filename: str
    mime_type: str
    size_bytes: int
    sha256_hash: str
    extension: str


def validate_upload_bytes(filename: str, data: bytes) -> ValidatedUpload:
    """Validate file extension, magic bytes, size, and decompression bomb limits."""
    settings = get_settings()
    if not data:
        raise ValueError("Uploaded file is empty")

    if len(data) > settings.max_upload_bytes:
        raise ValueError(
            f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB"
        )

    safe_name = Path(filename.replace("\\", "/")).name.strip()
    if not safe_name or safe_name in {".", ".."}:
        raise ValueError("Invalid filename")

    lower_name = safe_name.lower()
    ext = ""
    for allowed_ext in ALLOWED_MIME_BY_EXT:
        if lower_name.endswith(allowed_ext):
            ext = allowed_ext
            break
    if not ext:
        raise ValueError("Unsupported file type. Allowed: PDF, PNG, JPG, JPEG, TIFF")

    mime_type = ALLOWED_MIME_BY_EXT[ext]

    # Magic bytes verification
    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise ValueError("Invalid PDF file signature")
    elif ext == ".png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Invalid PNG file signature")
    elif ext in {".jpg", ".jpeg"}:
        if not data.startswith(b"\xff\xd8\xff"):
            raise ValueError("Invalid JPEG file signature")
    elif ext in {".tif", ".tiff"}:
        if not (data.startswith(b"II*\x00") or data.startswith(b"MM\x00*")):
            raise ValueError("Invalid TIFF file signature")

    # Decompression bomb protection for images
    if ext != ".pdf":
        Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
        except Exception as exc:
            raise ValueError(f"Corrupted or unsafe image file: {exc}") from exc

    sha256 = hashlib.sha256(data).hexdigest()
    return ValidatedUpload(
        filename=safe_name,
        mime_type=mime_type,
        size_bytes=len(data),
        sha256_hash=sha256,
        extension=ext,
    )
