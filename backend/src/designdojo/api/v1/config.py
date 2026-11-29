"""API endpoints managing runtime credentials and LLM/OpenJev provider configuration."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from designdojo.core.dependencies import get_config_service
from designdojo.schemas.config import (
    ConfigResponse,
    ConfigUpdateRequest,
    ConfigUpdateResponse,
    JevHealthCheckRequest,
    JevHealthCheckResponse,
)
from designdojo.services.config_service import ConfigService

router = APIRouter(prefix="/api/config", tags=["Configuration"])


@router.get("", response_model=ConfigResponse)
async def get_config(
    service: ConfigService = Depends(get_config_service),
) -> ConfigResponse:
    """Returns the currently active LLM provider, OpenJev state, and masked key status."""
    return service.get_config_status()


@router.post("", response_model=ConfigUpdateResponse)
async def update_config(
    payload: ConfigUpdateRequest,
    service: ConfigService = Depends(get_config_service),
) -> ConfigUpdateResponse:
    """Updates runtime provider & OpenJev credentials and persists to ~/.designdojo/config.json."""
    return service.update_config(payload)


@router.post("/jev/health", response_model=JevHealthCheckResponse)
async def test_jev_connection(
    payload: JevHealthCheckRequest,
    service: ConfigService = Depends(get_config_service),
) -> JevHealthCheckResponse:
    """Probes the configured or supplied OpenJev `/health` endpoint."""
    return service.check_jev_health(payload)
