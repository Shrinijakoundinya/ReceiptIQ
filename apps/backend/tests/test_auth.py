import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app


def test_register_success(unauth_client):
    suffix = uuid.uuid4().hex[:8]
    email = f"user_{suffix}@receiptiq.local"
    payload = {
        "email": email,
        "password": "StrongPassword123!",
        "full_name": "Registered User",
    }
    response = unauth_client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert "user" in data
    user = data["user"]
    assert user["email"] == email
    assert user["full_name"] == "Registered User"
    assert user["is_active"] is True
    assert "hashed_password" not in user
    assert "password" not in user


def test_register_duplicate_email(unauth_client):
    suffix = uuid.uuid4().hex[:8]
    email = f"dup_{suffix}@receiptiq.local"
    payload = {
        "email": email,
        "password": "StrongPassword123!",
        "full_name": "Original User",
    }
    res1 = unauth_client.post("/api/v1/auth/register", json=payload)
    assert res1.status_code == 201

    # Attempt to register duplicate email
    res2 = unauth_client.post("/api/v1/auth/register", json=payload)
    assert res2.status_code == 400
    assert "already registered" in res2.json()["detail"]


def test_register_invalid_email(unauth_client):
    payload = {
        "email": "not-an-email",
        "password": "StrongPassword123!",
    }
    response = unauth_client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422


def test_register_short_password(unauth_client):
    payload = {
        "email": f"short_{uuid.uuid4().hex[:6]}@receiptiq.local",
        "password": "short",
    }
    response = unauth_client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422


def test_login_success(unauth_client):
    suffix = uuid.uuid4().hex[:8]
    email = f"login_{suffix}@receiptiq.local"
    password = "MySecretPassword99!"

    # 1. Register
    reg_res = unauth_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Login Tester"},
    )
    assert reg_res.status_code == 201

    # 2. Login
    login_res = unauth_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200
    data = login_res.json()
    assert "access_token" in data
    assert data["user"]["email"] == email

    # Verify HttpOnly cookie was set
    assert "receiptiq_access_token" in login_res.cookies


def test_login_incorrect_password(unauth_client):
    suffix = uuid.uuid4().hex[:8]
    email = f"wrongpw_{suffix}@receiptiq.local"

    unauth_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "CorrectPassword123!"},
    )

    login_res = unauth_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword999!"},
    )
    assert login_res.status_code == 401
    assert "Invalid email or password" in login_res.json()["detail"]


def test_login_nonexistent_email(unauth_client):
    login_res = unauth_client.post(
        "/api/v1/auth/login",
        json={"email": f"ghost_{uuid.uuid4().hex[:8]}@receiptiq.local", "password": "Password123!"},
    )
    assert login_res.status_code == 401


def test_get_me_authenticated(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 200
    data = response.json()
    assert "id" in data
    assert "email" in data
    assert data["is_active"] is True
    assert "hashed_password" not in data


def test_get_me_unauthenticated(unauth_client):
    response = unauth_client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_get_me_invalid_token(unauth_client):
    response = unauth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid.fake.token"},
    )
    assert response.status_code == 401


def test_logout(unauth_client):
    # Log in first to get cookie
    suffix = uuid.uuid4().hex[:8]
    email = f"logout_{suffix}@receiptiq.local"
    password = "Password123!"

    unauth_client.post("/api/v1/auth/register", json={"email": email, "password": password})
    login_res = unauth_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    token = login_res.json()["access_token"]

    # Logout
    logout_res = unauth_client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert logout_res.status_code == 200
    assert logout_res.json()["message"] == "Successfully logged out"
