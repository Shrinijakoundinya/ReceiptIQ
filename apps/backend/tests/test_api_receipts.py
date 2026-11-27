import io
import uuid
import pytest
from tests.fixtures import (
    create_synthetic_image,
    create_synthetic_pdf,
    create_spoofed_file,
)


def test_upload_valid_jpeg(client):
    img_bytes = create_synthetic_image("GROCERY MART\nTOTAL $14.50", format="JPEG")
    files = {"file": ("grocery.jpg", io.BytesIO(img_bytes), "image/jpeg")}

    response = client.post("/api/v1/receipts/upload", files=files)
    assert response.status_code == 201
    data = response.json()
    assert "receipt_id" in data
    assert "file_id" in data
    assert data["status"] == "uploaded"
    assert data["mime_type"] == "image/jpeg"
    assert data["original_filename"] == "grocery.jpg"


def test_upload_valid_pdf(client):
    pdf_bytes = create_synthetic_pdf("INVOICE #9981\nAMOUNT: $85.00")
    files = {"file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")}

    response = client.post("/api/v1/receipts/upload", files=files)
    assert response.status_code == 201
    data = response.json()
    assert data["mime_type"] == "application/pdf"


def test_upload_spoofed_file_rejected(client):
    spoofed = create_spoofed_file()
    files = {"file": ("receipt.png", io.BytesIO(spoofed), "image/png")}

    response = client.post("/api/v1/receipts/upload", files=files)
    assert response.status_code == 415
    data = response.json()
    assert "Unsupported file type" in data["detail"]


def test_list_receipts(client):
    response = client.get("/api/v1/receipts?limit=10&offset=0")
    assert response.status_code == 200
    data = response.json()
    assert "items" in data
    assert "total" in data
    assert isinstance(data["items"], list)


def test_get_receipt_not_found(client):
    fake_id = uuid.uuid4()
    response = client.get(f"/api/v1/receipts/{fake_id}")
    assert response.status_code == 404


def test_end_to_end_upload_process_and_get_ocr(client):
    # 1. Upload receipt
    img_bytes = create_synthetic_image("RESTAURANT RECEIPT\nBURGER $10.00\nSODA $2.50\nTOTAL $12.50")
    files = {"file": ("diner.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    assert upload_res.status_code == 201
    receipt_id = upload_res.json()["receipt_id"]

    # 2. Query OCR before processing (should be 404)
    ocr_early = client.get(f"/api/v1/receipts/{receipt_id}/ocr")
    assert ocr_early.status_code == 404

    # 3. Process receipt (preprocessor + OCR)
    process_res = client.post(f"/api/v1/receipts/{receipt_id}/process")
    assert process_res.status_code == 200
    proc_data = process_res.json()
    assert proc_data["receipt_id"] == receipt_id
    assert proc_data["status"] in ("completed", "needs_review")
    assert proc_data["word_count"] > 0
    assert proc_data["average_confidence"] > 0

    # 4. Fetch structured OCR output
    ocr_res = client.get(f"/api/v1/receipts/{receipt_id}/ocr")
    assert ocr_res.status_code == 200
    ocr_data = ocr_res.json()
    assert ocr_data["receipt_id"] == receipt_id
    assert len(ocr_data["full_text"]) > 0
    assert len(ocr_data["words"]) > 0

    # Validate word bounding box payload
    word = ocr_data["words"][0]
    assert "text" in word
    assert "confidence" in word
    assert "left" in word
    assert "top" in word
    assert "width" in word
    assert "height" in word
    assert word["confidence"] >= 0.0

    # 5. Fetch receipt record to verify DB persistence
    receipt_get = client.get(f"/api/v1/receipts/{receipt_id}")
    assert receipt_get.status_code == 200
    r_data = receipt_get.json()
    assert r_data["raw_ocr_text"] == ocr_data["full_text"]
    assert r_data["confidence_score"] is not None
