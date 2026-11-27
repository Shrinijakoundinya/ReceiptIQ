import uuid
import pytest
from fastapi.testclient import TestClient
from app.api.v1.auth import reset_auth_rate_limiter
from app.main import app


@pytest.fixture
def unauth_client():
    """Unauthenticated client for testing 401 unauthorized behavior."""
    reset_auth_rate_limiter()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def client():
    """Client authenticated with a unique test tenant user."""
    reset_auth_rate_limiter()
    with TestClient(app) as c:
        unique_suffix = uuid.uuid4().hex[:8]
        email = f"test_{unique_suffix}@receiptiq.local"
        password = "SecurePassword123!"

        reg_res = c.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "full_name": f"Test Tenant {unique_suffix}",
            },
        )
        assert reg_res.status_code == 201, f"Test user registration failed: {reg_res.text}"
        token = reg_res.json()["access_token"]
        c.headers["Authorization"] = f"Bearer {token}"
        yield c
