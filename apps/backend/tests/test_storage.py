import hashlib
import uuid
import pytest
from app.core.exceptions import (
    FileTooLargeError,
    FileValidationError,
    UnsupportedMediaTypeError,
)
from app.services.storage import StorageService
from tests.fixtures import (
    create_corrupt_image,
    create_spoofed_file,
    create_synthetic_image,
    create_synthetic_pdf,
)


@pytest.fixture
def storage(tmp_path):
    return StorageService(base_storage_path=tmp_path)


def test_valid_jpeg_upload(storage):
    jpeg_bytes = create_synthetic_image(format="JPEG")
    receipt_id = uuid.uuid4()
    result = storage.save_file(receipt_id, jpeg_bytes, "store_receipt.jpg")

    assert result.mime_type == "image/jpeg"
    assert result.original_filename == "store_receipt.jpg"
    assert result.file_size_bytes == len(jpeg_bytes)
    assert result.file_hash_sha256 == hashlib.sha256(jpeg_bytes).hexdigest()
    assert result.width == 600
    assert result.height == 800
    assert result.page_count == 1


def test_valid_png_upload(storage):
    png_bytes = create_synthetic_image(format="PNG")
    receipt_id = uuid.uuid4()
    result = storage.save_file(receipt_id, png_bytes, "market_slip.png")

    assert result.mime_type == "image/png"
    assert result.file_size_bytes == len(png_bytes)
    assert result.width == 600
    assert result.height == 800


def test_valid_pdf_upload(storage):
    pdf_bytes = create_synthetic_pdf()
    receipt_id = uuid.uuid4()
    result = storage.save_file(receipt_id, pdf_bytes, "invoice.pdf")

    assert result.mime_type == "application/pdf"
    assert result.page_count == 1
    assert result.file_size_bytes == len(pdf_bytes)


def test_spoofed_extension_rejected(storage):
    spoofed = create_spoofed_file()
    receipt_id = uuid.uuid4()

    with pytest.raises(UnsupportedMediaTypeError) as exc:
        storage.save_file(receipt_id, spoofed, "fake_receipt.jpg")
    assert "Unsupported file type" in str(exc.value.message)


def test_invalid_file_signature_rejected(storage):
    garbage = b"\x00\x01\x02\x03\x04\x05\x06\x07"
    receipt_id = uuid.uuid4()

    with pytest.raises(UnsupportedMediaTypeError):
        storage.save_file(receipt_id, garbage, "unknown.bin")


def test_empty_file_rejected(storage):
    receipt_id = uuid.uuid4()
    with pytest.raises(FileValidationError, match="empty"):
        storage.save_file(receipt_id, b"", "empty.jpg")


def test_oversized_file_rejected(storage, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "MAX_UPLOAD_SIZE_BYTES", 500)
    receipt_id = uuid.uuid4()

    data = create_synthetic_image()  # > 500 bytes
    with pytest.raises(FileTooLargeError):
        storage.save_file(receipt_id, data, "large.jpg")


def test_corrupt_image_rejected(storage):
    corrupt = create_corrupt_image()
    receipt_id = uuid.uuid4()

    with pytest.raises(FileValidationError, match="Corrupted or invalid image"):
        storage.save_file(receipt_id, corrupt, "broken.jpg")
