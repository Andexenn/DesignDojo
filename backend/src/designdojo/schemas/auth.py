"""Request/response models for the cloud-only account endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)
    display_name: str = Field(default="", max_length=120)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=512)


class ClaimGuestRequest(BaseModel):
    """Adopts the sessions owned by an anonymous guest token onto the caller's account."""

    guest_token: str = Field(min_length=16, max_length=512)


class ClaimGuestResponse(BaseModel):
    claimed: int
    status: str = "ok"


class UserOut(BaseModel):
    user_id: str
    email: str
    display_name: str
    created_at: str


class TokenPair(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str
