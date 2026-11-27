"""Integration tests for Human Review, Field Corrections, Audit Trail, and Categories."""

import io
from decimal import Decimal
import pytest
from tests.fixtures import create_synthetic_image


def test_review_summary_and_file_serving(client):
    """Test retrieving full review dashboard summary and downloading physical receipt file."""
    img_bytes = create_synthetic_image("WHOLE FOODS\nTOTAL $45.00", format="JPEG")
    files = {"file": ("whole_foods.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    assert upload_res.status_code == 201
    receipt_id = upload_res.json()["receipt_id"]

    # 1. Physical file streaming endpoint
    file_res = client.get(f"/api/v1/receipts/{receipt_id}/file")
    assert file_res.status_code == 200
    assert file_res.headers["content-type"] == "image/jpeg"
    assert len(file_res.content) == len(img_bytes)

    # 2. Get review summary before extraction
    review_res = client.get(f"/api/v1/receipts/{receipt_id}/review")
    assert review_res.status_code == 200
    data = review_res.json()
    assert data["receipt_id"] == receipt_id
    assert data["status"] == "uploaded"
    assert data["original_filename"] == "whole_foods.jpg"
    assert data["file_url"] == f"/api/v1/receipts/{receipt_id}/file"


def test_field_corrections_and_audit_history(client):
    """Test submitting field corrections, incrementing version, and recording audit logs."""
    img_bytes = create_synthetic_image("MART\nTOTAL $10.00", format="JPEG")
    files = {"file": ("mart.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    receipt_id = upload_res.json()["receipt_id"]

    client.post(f"/api/v1/receipts/{receipt_id}/process?engine=mock")
    client.post(f"/api/v1/receipts/{receipt_id}/extract?engine=mock")

    # Submit field corrections
    correction_payload = {
        "merchant_name": "Corrected Mart Superstore",
        "merchant_address": "456 Market St, San Francisco, CA",
        "transaction_date": "2024-06-15",
        "currency": "USD",
        "receipt_number": "CORR-8812",
        "subtotal": "80.00",
        "tax": "8.00",
        "discount": "0.00",
        "tip": "0.00",
        "total": "88.00",
        "line_items": [
            {
                "description": "Organic Apples",
                "quantity": "2.00",
                "unit_price": "40.00",
                "line_total": "80.00",
            }
        ],
        "category_slug": "groceries",
        "notes": "Fixed misspelled merchant and verified line items",
    }

    correct_res = client.put(f"/api/v1/receipts/{receipt_id}/correct", json=correction_payload)
    assert correct_res.status_code == 200
    corr_data = correct_res.json()

    assert corr_data["version"] == 1
    assert corr_data["merchant_name"] == "Corrected Mart Superstore"
    assert corr_data["total"] == "88.00"
    assert corr_data["validation"]["is_valid"] is True
    assert corr_data["validation"]["arithmetic_consistent"] is True
    assert "merchant_name" in corr_data["changed_fields"]

    # Verify audit trail
    audit_res = client.get(f"/api/v1/receipts/{receipt_id}/audit-trail")
    assert audit_res.status_code == 200
    logs = audit_res.json()
    assert len(logs) >= 2
    actions = [log["action"] for log in logs]
    assert "FIELD_CORRECTION" in actions

    # Verify review summary reflects corrected values
    review_res = client.get(f"/api/v1/receipts/{receipt_id}/review")
    assert review_res.status_code == 200
    rev = review_res.json()
    assert rev["is_corrected"] is True
    assert rev["correction_version"] == 1
    assert rev["merchant"]["name"] == "Corrected Mart Superstore"
    assert rev["financial"]["total"] == "88.00"
    assert rev["can_approve"] is True


def test_approval_workflow_and_blocking_on_discrepancy(client):
    """Verify approval succeeds when balanced, but is blocked when critical discrepancy exists."""
    img_bytes = create_synthetic_image("CAFE\nTOTAL $20.00", format="JPEG")
    files = {"file": ("cafe.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    receipt_id = upload_res.json()["receipt_id"]

    # 1. Introduce arithmetic mismatch via correction
    bad_payload = {
        "merchant_name": "Corner Cafe",
        "total": "50.00",
        "subtotal": "20.00",
        "tax": "2.00",
        # Discrepancy: subtotal (20) + tax (2) = 22 != total (50)
        "line_items": [],
        "notes": "Testing discrepancy rejection",
    }
    client.put(f"/api/v1/receipts/{receipt_id}/correct", json=bad_payload)

    # Attempt approve -> Must be rejected with 422
    approve_fail = client.post(f"/api/v1/receipts/{receipt_id}/approve", json={"notes": "Try approve"})
    assert approve_fail.status_code == 422
    assert "Cannot approve receipt" in approve_fail.json()["detail"]

    # 2. Fix the math
    fixed_payload = {
        "merchant_name": "Corner Cafe",
        "subtotal": "20.00",
        "tax": "2.00",
        "total": "22.00",
        "line_items": [],
        "notes": "Fixed total to 22.00",
    }
    client.put(f"/api/v1/receipts/{receipt_id}/correct", json=fixed_payload)

    # Now approval must succeed
    approve_ok = client.post(f"/api/v1/receipts/{receipt_id}/approve", json={"notes": "Manager signed off"})
    assert approve_ok.status_code == 200
    assert approve_ok.json()["status"] == "approved"


def test_rejection_workflow(client):
    """Verify rejecting receipt updates status, requires reason, and writes audit record."""
    img_bytes = create_synthetic_image("STORE", format="JPEG")
    files = {"file": ("store.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    receipt_id = upload_res.json()["receipt_id"]

    # Reject without reason must fail validation
    fail_res = client.post(f"/api/v1/receipts/{receipt_id}/reject", json={"reason": ""})
    assert fail_res.status_code == 422

    # Reject with valid reason
    reject_res = client.post(
        f"/api/v1/receipts/{receipt_id}/reject",
        json={"reason": "Unreadable receipt image", "notes": "Please re-upload higher resolution photo"},
    )
    assert reject_res.status_code == 200
    assert reject_res.json()["status"] == "rejected"

    # Check audit log contains rejection
    audit_res = client.get(f"/api/v1/receipts/{receipt_id}/audit-trail")
    logs = audit_res.json()
    assert any(log["action"] == "REJECT" for log in logs)


def test_duplicate_detection(client):
    """Verify exact SHA-256 duplicate detection across multiple uploads."""
    img_bytes = create_synthetic_image("TARGET RECEIPT\nTOTAL $12.34", format="JPEG")

    # Upload 1
    files1 = {"file": ("receipt_orig.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    res1 = client.post("/api/v1/receipts/upload", files=files1)
    receipt_id_1 = res1.json()["receipt_id"]

    # Upload 2 (identical file content)
    files2 = {"file": ("receipt_copy.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    res2 = client.post("/api/v1/receipts/upload", files=files2)
    receipt_id_2 = res2.json()["receipt_id"]

    # Check duplicates on upload 2
    dup_res = client.get(f"/api/v1/receipts/{receipt_id_2}/duplicates")
    assert dup_res.status_code == 200
    candidates = dup_res.json()

    assert len(candidates) >= 1
    exact_matches = [c for c in candidates if c["match_type"] == "EXACT_FILE"]
    assert len(exact_matches) >= 1
    conflicting_ids = [str(c["conflicting_receipt_id"]) for c in exact_matches]
    assert str(receipt_id_1) in conflicting_ids
    assert exact_matches[0]["similarity_score"] == 1.0


def test_categories_listing_and_assignment(client):
    """Test category taxonomy listing and manual receipt category assignment."""
    # List categories
    cat_res = client.get("/api/v1/categories")
    assert cat_res.status_code == 200
    categories = cat_res.json()
    assert len(categories) >= 10
    slugs = [c["slug"] for c in categories]
    assert "groceries" in slugs
    assert "transportation" in slugs

    # Upload receipt
    img_bytes = create_synthetic_image("SHELL GAS STATION", format="JPEG")
    files = {"file": ("gas.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    receipt_id = upload_res.json()["receipt_id"]

    # Assign category
    patch_res = client.patch(f"/api/v1/receipts/{receipt_id}/category?category_slug=transportation")
    assert patch_res.status_code == 200
    assert patch_res.json()["category"] == "Transportation"
