import io
import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app
from tests.fixtures import create_synthetic_image


def create_authenticated_client(email_prefix: str) -> tuple[TestClient, dict]:
    """Helper to register and instantiate an authenticated client with user info."""
    client = TestClient(app)
    suffix = uuid.uuid4().hex[:8]
    email = f"{email_prefix}_{suffix}@receiptiq.local"
    password = "SecurePassword123!"
    full_name = f"Tenant {email_prefix}"

    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )
    assert res.status_code == 201
    data = res.json()
    token = data["access_token"]
    user = data["user"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client, user


def test_cross_tenant_isolation_reads_and_mutations():
    client_a, user_a = create_authenticated_client("user_a")
    client_b, user_b = create_authenticated_client("user_b")

    # 1. User A uploads a receipt
    img_bytes = create_synthetic_image("SECRET INVOICE\nTOTAL $1000.00")
    files = {"file": ("secret.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client_a.post("/api/v1/receipts/upload", files=files)
    assert upload_res.status_code == 201
    receipt_a_id = upload_res.json()["receipt_id"]

    # 2. User B lists receipts -> User A's receipt must NOT be present
    list_res_b = client_b.get("/api/v1/receipts")
    assert list_res_b.status_code == 200
    receipt_ids_b = [r["id"] for r in list_res_b.json()["items"]]
    assert receipt_a_id not in receipt_ids_b

    # 3. User B attempts direct GET receipt -> 404
    assert client_b.get(f"/api/v1/receipts/{receipt_a_id}").status_code == 404

    # 4. User B attempts to download original file -> 404
    assert client_b.get(f"/api/v1/receipts/{receipt_a_id}/file").status_code == 404

    # 5. User B attempts to trigger OCR processing -> 404
    assert client_b.post(f"/api/v1/receipts/{receipt_a_id}/process").status_code == 404

    # 6. User B attempts to read OCR -> 404
    assert client_b.get(f"/api/v1/receipts/{receipt_a_id}/ocr").status_code == 404

    # 7. User B attempts extraction -> 404
    assert client_b.post(f"/api/v1/receipts/{receipt_a_id}/extract").status_code == 404
    assert client_b.get(f"/api/v1/receipts/{receipt_a_id}/extraction").status_code == 404
    assert client_b.get(f"/api/v1/receipts/{receipt_a_id}/validation").status_code == 404

    # 8. User B attempts review dashboard -> 404
    assert client_b.get(f"/api/v1/receipts/{receipt_a_id}/review").status_code == 404

    # 9. User B attempts field correction -> 404
    corr_payload = {
        "merchant_name": "Hacked Merchant",
        "total": "999.00",
    }
    assert client_b.put(f"/api/v1/receipts/{receipt_a_id}/correct", json=corr_payload).status_code == 404

    # 10. User B attempts approval -> 404
    assert client_b.post(f"/api/v1/receipts/{receipt_a_id}/approve", json={}).status_code == 404

    # 11. User B attempts rejection -> 404
    assert client_b.post(f"/api/v1/receipts/{receipt_a_id}/reject", json={"reason": "Malicious"}).status_code == 404

    # 12. User B attempts audit trail read -> 404
    assert client_b.get(f"/api/v1/receipts/{receipt_a_id}/audit-trail").status_code == 404

    # 13. User B attempts category assignment -> 404
    assert client_b.patch(f"/api/v1/receipts/{receipt_a_id}/category?category_slug=meals").status_code == 404


def test_duplicate_privacy_cross_tenant_no_leak():
    """Ensure duplicate detection NEVER leaks another tenant's receipts or presence."""
    client_a, _ = create_authenticated_client("dup_user_a")
    client_b, _ = create_authenticated_client("dup_user_b")

    shared_image_bytes = create_synthetic_image("IDENTICAL RECEIPT CONTENT\nTOTAL $45.00")

    # User A uploads image
    files_a = {"file": ("receipt.jpg", io.BytesIO(shared_image_bytes), "image/jpeg")}
    res_a = client_a.post("/api/v1/receipts/upload", files=files_a)
    assert res_a.status_code == 201
    receipt_a_id = res_a.json()["receipt_id"]

    # User B uploads the exact same image
    files_b1 = {"file": ("receipt.jpg", io.BytesIO(shared_image_bytes), "image/jpeg")}
    res_b1 = client_b.post("/api/v1/receipts/upload", files=files_b1)
    assert res_b1.status_code == 201
    receipt_b1_id = res_b1.json()["receipt_id"]

    # User B checks for duplicates on their receipt
    dup_res_b1 = client_b.get(f"/api/v1/receipts/{receipt_b1_id}/duplicates")
    assert dup_res_b1.status_code == 200
    candidates_b1 = dup_res_b1.json()

    # User B must NOT see User A's receipt as a duplicate candidate!
    candidate_ids = [c["conflicting_receipt_id"] for c in candidates_b1]
    assert receipt_a_id not in candidate_ids
    assert len(candidates_b1) == 0

    # Now User B uploads a SECOND receipt with the same image
    files_b2 = {"file": ("receipt2.jpg", io.BytesIO(shared_image_bytes), "image/jpeg")}
    res_b2 = client_b.post("/api/v1/receipts/upload", files=files_b2)
    assert res_b2.status_code == 201
    receipt_b2_id = res_b2.json()["receipt_id"]

    # User B checks duplicates for receipt_b2: it SHOULD find receipt_b1, but NOT receipt_a
    dup_res_b2 = client_b.get(f"/api/v1/receipts/{receipt_b2_id}/duplicates")
    assert dup_res_b2.status_code == 200
    candidates_b2 = dup_res_b2.json()
    candidate_ids_b2 = [c["conflicting_receipt_id"] for c in candidates_b2]

    assert receipt_b1_id in candidate_ids_b2
    assert receipt_a_id not in candidate_ids_b2


def test_audit_trail_records_authenticated_user_id():
    """Verify audit entries record the actual authenticated user ID."""
    client, user = create_authenticated_client("auditor")

    img_bytes = create_synthetic_image("AUDIT TEST RECEIPT\nTOTAL $25.00")
    files = {"file": ("audit.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    upload_res = client.post("/api/v1/receipts/upload", files=files)
    assert upload_res.status_code == 201
    receipt_id = upload_res.json()["receipt_id"]

    # Perform field correction
    corr_payload = {
        "merchant_name": "Audit Verified Store",
        "total": "25.00",
        "category_slug": "groceries",
    }
    corr_res = client.put(f"/api/v1/receipts/{receipt_id}/correct", json=corr_payload)
    assert corr_res.status_code == 200

    # Check audit trail
    audit_res = client.get(f"/api/v1/receipts/{receipt_id}/audit-trail")
    assert audit_res.status_code == 200
    logs = audit_res.json()
    assert len(logs) > 0

    # Ensure every audit log entry is linked to this authenticated user
    for log in logs:
        assert log["user_id"] == user["id"]
        assert log["user_id"] != "00000000-0000-0000-0000-000000000001"
