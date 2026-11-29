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
    jev_enabled: bool | None = Field(
        default=None,
        description="Enable OpenJev NLI decision verifier (False falls back to LLM only)",
    )
    jev_mode: str | None = Field(default=None, description="OpenJev mode: off | shadow | active")
    jev_strategy: str | None = Field(
        default=None, description="OpenJev strategy: selective | always"
    )
    jev_base_url: str | None = Field(default=None, description="OpenJev server base URL")
    jev_api_key: str | None = Field(default=None, description="OpenJev Bearer API key / token")


class ConfigResponse(BaseModel):
    provider: str
    model: str
    base_url: str | None = None
    has_key: bool
    masked_key: str
    provider_defaults: dict[str, ProviderDefault] = Field(default_factory=dict)
    jev_enabled: bool = False
    jev_mode: str = "off"
    jev_strategy: str = "selective"
    jev_base_url: str = ""
    jev_has_key: bool = False
    jev_masked_key: str = ""


class ConfigUpdateResponse(BaseModel):
    status: str = "updated"
    provider: str
    model: str
    has_key: bool
    jev_enabled: bool = False
    jev_mode: str = "off"
    jev_strategy: str = "selective"
    jev_base_url: str = ""
    jev_has_key: bool = False


class JevHealthCheckRequest(BaseModel):
    jev_base_url: str | None = Field(default=None, description="OpenJev URL to probe")
    jev_api_key: str | None = Field(default=None, description="OpenJev API key / token")


class JevHealthCheckResponse(BaseModel):
    ok: bool
    status: str = "unreachable"
    device: str = ""
    rss_gib: float | None = None
    duration_ms: float = 0.0
    error: str | None = None
