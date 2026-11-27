"""Pydantic v2 schemas for Authentication, Registration, and User identities."""

from datetime import datetime
import re
from typing import Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator


def _check_email(v: str) -> str:
    v = v.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
        raise ValueError("Invalid email format")
    return v


class UserRegisterRequest(BaseModel):
    """Payload for user self-registration."""
    email: str = Field(description="Unique email address")
    password: str = Field(min_length=8, description="Secure password (minimum 8 characters)")
    full_name: Optional[str] = Field(default=None, max_length=255, description="Full name")

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _check_email(v)


class UserLoginRequest(BaseModel):
    """Payload for password-based authentication."""
    email: str = Field(description="Registered email address")
    password: str = Field(description="Account password")

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _check_email(v)


class UserResponse(BaseModel):
    """Safe public representation of user identity with zero credentials exposure."""
    id: uuid.UUID
    email: str
    full_name: Optional[str] = None
    is_active: bool
    is_superuser: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    """JWT Bearer token response."""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
