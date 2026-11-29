"""API endpoints for inspecting and purging local observability traces."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends

from designdojo.core.dependencies import get_trace_service
from designdojo.schemas.observability import TraceClearResponse, TraceListResponse
from designdojo.services.trace_service import TraceService

router = APIRouter(prefix="/api/traces", tags=["Observability"])


@router.get("", response_model=TraceListResponse)
async def list_traces(
    session_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    service: TraceService = Depends(get_trace_service),
) -> TraceListResponse:
    """Lists local execution traces off the event loop."""
    return await asyncio.to_thread(
        service.list_traces,
        session_id=session_id,
        status=status,
        limit=limit,
        offset=offset,
    )


@router.get("/stats")
async def get_trace_stats(
    service: TraceService = Depends(get_trace_service),
) -> dict[str, Any]:
    """Returns aggregated latency, token usage, and error statistics."""
    return await asyncio.to_thread(service.get_trace_stats)


@router.get("/{trace_id}")
async def get_trace(
    trace_id: str,
    service: TraceService = Depends(get_trace_service),
) -> dict[str, Any]:
    """Retrieves full trace details with hierarchical spans and attributes."""
    return await asyncio.to_thread(service.get_trace, trace_id)


@router.delete("", response_model=TraceClearResponse)
async def clear_traces(
    session_id: str | None = None,
    service: TraceService = Depends(get_trace_service),
) -> TraceClearResponse:
    """Clears local traces from SQLite."""
    return await asyncio.to_thread(service.clear_traces, session_id=session_id)
