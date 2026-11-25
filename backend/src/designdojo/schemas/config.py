"""Pydantic schemas for runtime provider credentials and configuration."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ProviderDefault(BaseModel):
    """Default model and API base URL for an LLM provider."""

    model: str
    base_url: str


class ConfigUpdateRequest(BaseModel):
    provider: str | None = Field(default=None, description="LLM provider name")
    api_key: str | None = Field(default=None, description="API key or token")
    model: str | None = Field(default=None, description="Model identifier")
    base_url: str | None = Field(default=None, description="Custom base URL")


class ConfigResponse(BaseModel):
    provider: str
    model: str
    base_url: str | None = None
    has_key: bool
    masked_key: str
    provider_defaults: dict[str, ProviderDefault] = Field(default_factory=dict)


class ConfigUpdateResponse(BaseModel):
    status: str = "updated"
    provider: str
    model: str
    has_key: bool
