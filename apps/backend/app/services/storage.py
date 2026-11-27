import hashlib
import io
import re
import uuid
from pathlib import Path
from typing import Optional, Tuple
from PIL import Image
import pypdf
from pydantic import BaseModel

from app.core.config import settings
from app.core.exceptions import (
    FileTooLargeError,
    FileValidationError,
    UnsupportedMediaTypeError,
)

# Guard against decompression bomb attacks (50 megapixels max)
Image.MAX_IMAGE_PIXELS = 50_000_000

# Canonical magic byte signatures
MAGIC_BYTES = {
    "image/jpeg": [b"\xFF\xD8\xFF"],
    "image/png": [b"\x89PNG\r\n\x1a\n"],
    "application/pdf": [b"%PDF-"],
}

MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "application/pdf": ".pdf",
}


class ValidatedUpload(BaseModel):
    """Metadata representing a validated and stored file."""

    storage_path: str
    original_filename: str
    sanitized_filename: str
    mime_type: str
    file_size_bytes: int
    file_hash_sha256: str
    perceptual_hash: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    page_count: int = 1


class StorageService:
    """Service handling secure file validation, hash calculation, and persistence."""

    def __init__(self, base_storage_path: Optional[Path] = None):
        self.base_path = base_storage_path or settings.STORAGE_PATH
        self.base_path.mkdir(parents=True, exist_ok=True)

    def validate_and_detect_type(self, content: bytes, client_filename: Optional[str] = None) -> str:
        """Inspect actual magic bytes to determine file type without trusting client metadata."""
        if not content or len(content) == 0:
            raise FileValidationError("Uploaded file is empty (0 bytes).")

        if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
            max_mb = settings.MAX_UPLOAD_SIZE_BYTES / (1024 * 1024)
            raise FileTooLargeError(
                f"File size ({len(content)} bytes) exceeds the maximum limit of {max_mb:.1f} MB."
            )

        for mime_type, signatures in MAGIC_BYTES.items():
            for sig in signatures:
                if content.startswith(sig):
                    return mime_type

        raise UnsupportedMediaTypeError(
            "Unsupported file type. File header does not match accepted formats (JPEG, PNG, PDF)."
        )

    def validate_content_integrity(self, content: bytes, mime_type: str) -> Tuple[Optional[int], Optional[int], int]:
        """Deep content validation to reject malformed, corrupted, or dimension-oversized files."""
        width = None
        height = None
        page_count = 1

        if mime_type in ("image/jpeg", "image/png"):
            try:
                # First pass: verify integrity
                img_stream = io.BytesIO(content)
                with Image.open(img_stream) as img:
                    img.verify()

                # Second pass: read dimensions safely
                img_stream.seek(0)
                with Image.open(img_stream) as img:
                    width, height = img.size

                if (
                    width > settings.MAX_IMAGE_DIMENSION
                    or height > settings.MAX_IMAGE_DIMENSION
                ):
                    raise FileValidationError(
                        f"Image dimensions ({width}x{height}) exceed maximum allowed limit of "
                        f"{settings.MAX_IMAGE_DIMENSION}x{settings.MAX_IMAGE_DIMENSION}."
                    )
                if width <= 0 or height <= 0:
                    raise FileValidationError("Invalid image dimensions (zero or negative).")

            except FileValidationError:
                raise
            except Exception as exc:
                raise FileValidationError(f"Corrupted or invalid image file: {exc}")

        elif mime_type == "application/pdf":
            try:
                pdf_stream = io.BytesIO(content)
                reader = pypdf.PdfReader(pdf_stream)
                page_count = len(reader.pages)

                if page_count == 0:
                    raise FileValidationError("PDF document has no pages.")

                if page_count > settings.MAX_PDF_PAGES:
                    raise FileValidationError(
                        f"PDF contains {page_count} pages, which exceeds the limit of {settings.MAX_PDF_PAGES}."
                    )

                if reader.is_encrypted:
                    raise FileValidationError("Password-protected or encrypted PDFs are not supported.")

            except FileValidationError:
                raise
            except Exception as exc:
                raise FileValidationError(f"Corrupted or invalid PDF document: {exc}")

        return width, height, page_count

    def sanitize_client_filename(self, filename: Optional[str]) -> str:
        """Strip dangerous path traversal characters and unsafe characters."""
        if not filename:
            return "unnamed_receipt"
        # Extract basename
        clean = Path(filename).name
        # Remove anything that isn't alphanumeric, dash, underscore, or period
        clean = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", clean)
        return clean or "unnamed_receipt"

    def save_file(
        self,
        receipt_id: uuid.UUID,
        content: bytes,
        original_filename: Optional[str] = None,
    ) -> ValidatedUpload:
        """Validate, compute SHA-256 hash, and persist file outside public access."""
        mime_type = self.validate_and_detect_type(content, original_filename)
        width, height, page_count = self.validate_content_integrity(content, mime_type)

        sha256_hash = hashlib.sha256(content).hexdigest()
        sanitized_original = self.sanitize_client_filename(original_filename)

        # Compute perceptual hash for images to support duplicate detection
        phash = None
        if mime_type in ("image/jpeg", "image/png"):
            from app.services.duplicates import compute_dhash
            phash = compute_dhash(content)

        ext = MIME_EXTENSIONS[mime_type]
        unique_file_name = f"{uuid.uuid4().hex}{ext}"

        receipt_dir = self.base_path / str(receipt_id)
        receipt_dir.mkdir(parents=True, exist_ok=True)

        target_path = receipt_dir / unique_file_name
        target_path.write_bytes(content)

        return ValidatedUpload(
            storage_path=str(target_path.resolve()),
            original_filename=sanitized_original,
            sanitized_filename=unique_file_name,
            mime_type=mime_type,
            file_size_bytes=len(content),
            file_hash_sha256=sha256_hash,
            perceptual_hash=phash,
            width=width,
            height=height,
            page_count=page_count,
        )

    def read_file(self, storage_path: str) -> bytes:
        """Safely read stored receipt file with strict directory traversal containment."""
        base_resolved = self.base_path.resolve()
        target_resolved = Path(storage_path).resolve()
        if not target_resolved.is_relative_to(base_resolved):
            raise FileValidationError(
                "Access denied: file path is outside the managed storage directory."
            )
        if not target_resolved.is_file():
            raise FileValidationError("Requested file does not exist on disk.")
        return target_resolved.read_bytes()


storage_service = StorageService()
