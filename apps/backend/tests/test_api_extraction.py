"""Integration tests for receipt extraction REST endpoints and database persistence."""

import io
from decimal import Decimal
import pytest
from tests.fixtures import create_synthetic_image


def test_end_to_end_extraction_with_mock_llm(client):
    """Test upload -> OCR process -> AI extraction with mock engine."""
    # 1. Upload
    img_bytes = create_synthetic_image("SUPERMARKET\nTOTAL: $54.20", format="JPEG")
    files = {"file": ("grocery.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    assert upload_res.status_code == 201
    receipt_id = upload_res.json()["receipt_id"]

    # 2. Process OCR (using mock engine)
    proc_res = client.post(f"/api/v1/receipts/{receipt_id}/process?engine=mock")
    assert proc_res.status_code == 200

    # 3. Extract using mock LLM
    ext_res = client.post(f"/api/v1/receipts/{receipt_id}/extract?engine=mock")
    assert ext_res.status_code == 200
    ext_data = ext_res.json()

    assert ext_data["receipt_id"] == receipt_id
    assert ext_data["extractor_name"] == "mock:llm-v1"
    assert ext_data["is_fallback"] is False
    assert ext_data["merchant"]["name"] == "Saathi Mart"
    assert ext_data["financial"]["total"] == "400.00"
    assert len(ext_data["line_items"]) == 2
    assert ext_data["validation"]["is_valid"] is True
    assert ext_data["overall_confidence"] > 0.0

    # 4. GET /extraction
    get_ext_res = client.get(f"/api/v1/receipts/{receipt_id}/extraction")
    assert get_ext_res.status_code == 200
    assert get_ext_res.json()["id"] == ext_data["id"]

    # 5. GET /validation
    val_res = client.get(f"/api/v1/receipts/{receipt_id}/validation")
    assert val_res.status_code == 200
    val_data = val_res.json()
    assert val_data["receipt_id"] == receipt_id
    assert val_data["is_valid"] is True
    assert val_data["arithmetic_consistent"] is True
    assert val_data["extracted_total"] == "400.00"


def test_extraction_with_rule_based_fallback(client):
    """Test extract endpoint explicitly using deterministic fallback."""
    img_bytes = create_synthetic_image("BAKERY SHOP\nTOTAL: 15.00", format="JPEG")
    files = {"file": ("bakery.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    receipt_id = upload_res.json()["receipt_id"]

    client.post(f"/api/v1/receipts/{receipt_id}/process?engine=mock")

    ext_res = client.post(f"/api/v1/receipts/{receipt_id}/extract?engine=rule_based")
    assert ext_res.status_code == 200
    data = ext_res.json()
    assert data["is_fallback"] is True
    assert "rule_based" in data["extractor_name"]


def test_extraction_idempotency_upsert(client):
    """Verify multiple extractions update existing record rather than failing unique constraints."""
    img_bytes = create_synthetic_image("STORE\nTOTAL: 10.00", format="JPEG")
    files = {"file": ("store.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    receipt_id = upload_res.json()["receipt_id"]

    client.post(f"/api/v1/receipts/{receipt_id}/process?engine=mock")

    # First extraction
    res1 = client.post(f"/api/v1/receipts/{receipt_id}/extract?engine=mock")
    assert res1.status_code == 200
    ext_id_1 = res1.json()["id"]

    # Second extraction on same receipt
    res2 = client.post(f"/api/v1/receipts/{receipt_id}/extract?engine=rule_based")
    assert res2.status_code == 200
    ext_id_2 = res2.json()["id"]

    # Must be the same primary key (upserted record)
    assert ext_id_1 == ext_id_2
    assert res2.json()["is_fallback"] is True


def test_extract_without_prior_ocr_fails(client):
    """Attempting extraction on un-processed receipt must return clear error."""
    img_bytes = create_synthetic_image("TEST", format="JPEG")
    files = {"file": ("test.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    receipt_id = upload_res.json()["receipt_id"]

    # Skip /process step and call /extract directly
    ext_res = client.post(f"/api/v1/receipts/{receipt_id}/extract")
    assert ext_res.status_code == 422
    assert "has not undergone OCR extraction yet" in ext_res.json()["detail"]
