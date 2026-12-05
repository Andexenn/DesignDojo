"""Pydantic schemas for runtime provider credentials and configuration."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CapabilitiesResponse(BaseModel):
    """Runtime deployment capabilities advertised to the web frontend."""

    mode: Literal["local", "cloud"] = "local"
    auth_enabled: bool = False
    config_persistence_allowed: bool = True
    ollama_supported: bool = True
    ssh_tunnel_supported: bool = True
    free_tier_available: bool = True
    openrouter_oauth: bool = True
    free_tier_turns_per_hour: int = 20
    free_tier_sessions_per_hour: int = 5
    free_tier_tokens_per_hour: int = 200_000


class SshTunnelConnectRequest(BaseModel):
    """Parameters to open a managed local SSH port-forward to a remote LLM/OpenJev VM."""

    host: str = Field(..., description="SSH config alias (e.g. counting-server) or user@ip")
    local_port: int = Field(default=8080, ge=1, le=65535)
    remote_host: str = Field(default="127.0.0.1")
    remote_port: int = Field(default=8080, ge=1, le=65535)
    user: str = Field(default="")
    port: int | None = Field(default=None, ge=1, le=65535)
    identity_file: str = Field(default="")


class SshTunnelStatusResponse(BaseModel):
    """Live status of the managed local SSH tunnel."""

    connected: bool = False
    pid: int | None = None
    host: str = ""
    user: str = ""
    port: int | None = None
    identity_file: str = ""
    local_port: int = 8080
    remote_host: str = "127.0.0.1"
    remote_port: int = 8080
    local_base_url: str = ""
    local_origin_url: str = ""
    error: str | None = None
    ssh_available: bool = True
    config_hosts: list[str] = Field(default_factory=list)


class ProviderDefault(BaseModel):
    """Default model and API base URL for an LLM provider."""

    model: str
    base_url: str


class TaskModelUpdate(BaseModel):
    """Optional model/endpoint override for one task (`analyzer`, `interviewer`, `vision`)."""

    provider: str | None = Field(default=None, description="Optional task-specific provider")
    model: str | None = Field(default=None, description="Optional task-specific model ID")
    base_url: str | None = Field(default=None, description="Optional task-specific Base URL")
    api_key: str | None = Field(default=None, description="Optional task-specific API key")
    clear_api_key: bool = Field(default=False, description="Clear any stored task-specific key")


class TaskModelConfig(BaseModel):
    """Sanitized status of an optional per-task model override."""

    provider: str = ""
    model: str = ""
    base_url: str = ""
    has_key: bool = False
    masked_key: str = ""


class ConfigUpdateRequest(BaseModel):
    provider: str | None = Field(default=None, description="LLM provider name")
    api_key: str | None = Field(default=None, description="API key or token")
    model: str | None = Field(default=None, description="Model identifier")
    base_url: str | None = Field(default=None, description="Custom base URL")
    llm_disable_thinking: bool | None = Field(
        default=None,
        description="Send enable_thinking=False for reasoning models on OpenAI-compatible hosts",
    )
    task_models: dict[str, TaskModelUpdate] | None = Field(
        default=None,
        description="Optional per-task model/endpoint overrides keyed by task role",
    )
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
    deployment_mode: Literal["local", "cloud"] = "local"
    provider: str
    model: str
    base_url: str | None = None
    has_key: bool
    masked_key: str
    llm_disable_thinking: bool = True
    provider_defaults: dict[str, ProviderDefault] = Field(default_factory=dict)
    task_models: dict[str, TaskModelConfig] = Field(default_factory=dict)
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
    llm_disable_thinking: bool = True
    task_models: dict[str, TaskModelConfig] = Field(default_factory=dict)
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


class ProviderModelsRequest(BaseModel):
    """Parameters to query available model IDs from the active or supplied LLM endpoint."""

    provider: str | None = Field(default=None, description="LLM provider name")
    base_url: str | None = Field(default=None, description="LLM base URL override")
    api_key: str | None = Field(default=None, description="Optional API key override")


class ProviderModelItem(BaseModel):
    """Single discovered model entry from an LLM server or provider API."""

    id: str
    owned_by: str = ""
    status: str = ""
    context_length: int | None = None


class ProviderModelsResponse(BaseModel):
    """Result of querying a provider or self-hosted server for available model IDs."""

    ok: bool
    provider: str
    base_url: str = ""
    models: list[ProviderModelItem] = Field(default_factory=list)
    source: str = ""
    error: str | None = None
