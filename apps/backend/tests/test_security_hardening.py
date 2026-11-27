"""Phase 7 security hardening tests covering headers, production config guards, rate limiting, and path traversal."""

from pathlib import Path
import pytest
from app.api.v1.auth import reset_auth_rate_limiter
from app.core.config import INSECURE_DEFAULT_DB_PASSWORD, INSECURE_DEFAULT_SECRET_KEY, Settings, settings
from app.core.exceptions import FileValidationError
from app.services.storage import StorageService


def test_http_security_headers_present(unauth_client):
    """Verify all HTTP responses include defensive security headers."""
    res = unauth_client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in res.headers.get("permissions-policy", "")
    assert res.headers.get("cache-control") == "no-store"


def test_readiness_probe_endpoint(unauth_client):
    """Verify /api/v1/ready readiness endpoint returns 200 when database is connected."""
    res = unauth_client.get("/api/v1/ready")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"


def test_production_config_rejects_default_secrets():
    """Verify Settings raises ValueError in production if default secrets or DEBUG=True are used."""
    # 1. DEBUG=True in production must fail
    with pytest.raises(ValueError, match="DEBUG must be False"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=True,
            SECRET_KEY="a" * 40,
            POSTGRES_PASSWORD="prod_strong_db_password_123",
        )

    # 2. Default insecure SECRET_KEY in production must fail
    with pytest.raises(ValueError, match="SECRET_KEY must be replaced"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            SECRET_KEY=INSECURE_DEFAULT_SECRET_KEY,
            POSTGRES_PASSWORD="prod_strong_db_password_123",
        )

    # 3. Short SECRET_KEY (<32 chars) in production must fail
    with pytest.raises(ValueError, match="at least 32 characters"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            SECRET_KEY="too-short-secret",
            POSTGRES_PASSWORD="prod_strong_db_password_123",
        )

    # 4. Default POSTGRES_PASSWORD in production must fail
    with pytest.raises(ValueError, match="POSTGRES_PASSWORD cannot use the development default"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            SECRET_KEY="a" * 40,
            POSTGRES_PASSWORD=INSECURE_DEFAULT_DB_PASSWORD,
        )

    # 5. Valid production configuration succeeds
    valid_prod = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="x" * 48,
        POSTGRES_PASSWORD="prod_strong_db_password_123",
    )
    assert valid_prod.ENVIRONMENT == "production"


def test_storage_read_file_blocks_path_traversal(tmp_path: Path):
    """Verify StorageService.read_file refuses to read any path outside base_storage_path."""
    managed_dir = tmp_path / "managed_receipts"
    service = StorageService(base_storage_path=managed_dir)

    outside_file = tmp_path / "secret_host_file.txt"
    outside_file.write_text("sensitive data", encoding="utf-8")

    with pytest.raises(FileValidationError, match="outside the managed storage directory"):
        service.read_file(str(outside_file))

    traversal_path = str(managed_dir / ".." / "secret_host_file.txt")
    with pytest.raises(FileValidationError, match="outside the managed storage directory"):
        service.read_file(traversal_path)


def test_auth_rate_limiting_blocks_brute_force(unauth_client, monkeypatch):
    """Verify sliding-window rate limiter returns 429 Too Many Requests when threshold exceeded."""
    reset_auth_rate_limiter()
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_PER_MINUTE", 3)

    payload = {"email": "ratelimit@receiptiq.local", "password": "WrongPassword123!"}
    for _ in range(3):
        r = unauth_client.post("/api/v1/auth/login", json=payload)
        assert r.status_code == 401

    blocked = unauth_client.post("/api/v1/auth/login", json=payload)
    assert blocked.status_code == 429
    assert "Too many authentication attempts" in blocked.json()["detail"]
    reset_auth_rate_limiter()


def test_unauthenticated_access_blocked_across_all_private_endpoints(unauth_client):
    """Verify all private receipt, category, analytics, and export endpoints reject unauthenticated requests."""
    fake_id = "00000000-0000-0000-0000-000000000099"
    protected_gets = [
        "/api/v1/auth/me",
        "/api/v1/categories",
        "/api/v1/receipts",
        f"/api/v1/receipts/{fake_id}",
        f"/api/v1/receipts/{fake_id}/ocr",
        f"/api/v1/receipts/{fake_id}/extraction",
        f"/api/v1/receipts/{fake_id}/validation",
        f"/api/v1/receipts/{fake_id}/file",
        f"/api/v1/receipts/{fake_id}/review",
        f"/api/v1/receipts/{fake_id}/audit-trail",
        f"/api/v1/receipts/{fake_id}/duplicates",
        "/api/v1/analytics/overview",
        "/api/v1/analytics/monthly-spending",
        "/api/v1/analytics/category-breakdown",
        "/api/v1/analytics/top-merchants",
        "/api/v1/analytics/recent-expenses",
        "/api/v1/analytics/spending-trends",
        "/api/v1/exports/receipts.csv",
        "/api/v1/exports/receipts.json",
        "/api/v1/exports/summary.csv",
    ]
    for path in protected_gets:
        res = unauth_client.get(path)
        assert res.status_code == 401, f"Expected 401 for unauthenticated GET {path}, got {res.status_code}"
