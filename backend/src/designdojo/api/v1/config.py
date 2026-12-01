"""API endpoints managing runtime credentials and LLM/OpenJev provider configuration."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends

from designdojo.core.dependencies import get_config_service
from designdojo.schemas.config import (
    CapabilitiesResponse,
    ConfigResponse,
    ConfigUpdateRequest,
    ConfigUpdateResponse,
    JevHealthCheckRequest,
    JevHealthCheckResponse,
    ProviderModelsRequest,
    ProviderModelsResponse,
    SshTunnelConnectRequest,
    SshTunnelStatusResponse,
)
from designdojo.services.config_service import ConfigService

router = APIRouter(prefix="/api/config", tags=["Configuration"])


@router.get("/capabilities", response_model=CapabilitiesResponse)
async def get_capabilities(
    service: ConfigService = Depends(get_config_service),
) -> CapabilitiesResponse:
    """Returns deployment mode (`local` vs `cloud`), BYOK rules, and free-tier quotas."""
    return await asyncio.to_thread(service.get_capabilities)


@router.get("", response_model=ConfigResponse)
async def get_config(
    service: ConfigService = Depends(get_config_service),
) -> ConfigResponse:
    """Returns the currently active LLM provider, OpenJev state, and masked key status."""
    return await asyncio.to_thread(service.get_config_status)


@router.post("", response_model=ConfigUpdateResponse)
async def update_config(
    payload: ConfigUpdateRequest,
    service: ConfigService = Depends(get_config_service),
) -> ConfigUpdateResponse:
    """Updates runtime provider & OpenJev credentials and persists to ~/.designdojo/config.json."""
    return await asyncio.to_thread(service.update_config, payload)


@router.post("/jev/health", response_model=JevHealthCheckResponse)
async def test_jev_connection(
    payload: JevHealthCheckRequest,
    service: ConfigService = Depends(get_config_service),
) -> JevHealthCheckResponse:
    """Asynchronously probes the configured or supplied OpenJev `/health` endpoint."""
    return await service.acheck_jev_health(payload)


@router.post("/models", response_model=ProviderModelsResponse)
async def list_provider_models(
    payload: ProviderModelsRequest,
    service: ConfigService = Depends(get_config_service),
) -> ProviderModelsResponse:
    """Discovers available model IDs from a configured or supplied LLM server/provider."""
    return await service.alist_provider_models(payload)


@router.get("/ssh/status", response_model=SshTunnelStatusResponse)
async def get_ssh_tunnel_status(
    service: ConfigService = Depends(get_config_service),
) -> SshTunnelStatusResponse:
    """Returns managed local SSH tunnel status and `~/.ssh/config` host aliases (local mode)."""
    return await asyncio.to_thread(service.get_ssh_tunnel_status)


@router.post("/ssh/connect", response_model=SshTunnelStatusResponse)
async def connect_ssh_tunnel(
    payload: SshTunnelConnectRequest,
    service: ConfigService = Depends(get_config_service),
) -> SshTunnelStatusResponse:
    """Opens a managed local SSH port-forward to a remote LLM/OpenJev VM (local mode)."""
    return await asyncio.to_thread(service.connect_ssh_tunnel, payload)


@router.post("/ssh/disconnect", response_model=SshTunnelStatusResponse)
async def disconnect_ssh_tunnel(
    service: ConfigService = Depends(get_config_service),
) -> SshTunnelStatusResponse:
    """Closes the managed local SSH tunnel (local mode)."""
    return await asyncio.to_thread(service.disconnect_ssh_tunnel)
