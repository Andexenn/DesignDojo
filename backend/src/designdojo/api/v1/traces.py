"""API endpoints for inspecting and purging local observability traces.

In cloud mode traces are readable only through a session the caller owns; there is no
share-token access because traces expose prompts and internal reasoning.
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends

from designdojo.config import Settings
from designdojo.core.dependencies import (
    authorize_session_or_403,
    get_checkpointer,
    get_settings,
    get_trace_service,
    require_session_identity,
)
from designdojo.core.session_access import SessionOwner
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.schemas.observability import TraceClearResponse, TraceListResponse
from designdojo.services.trace_service import TraceService

router = APIRouter(prefix="/api/traces", tags=["Observability"])


def _owned_session_ids(
    identity: SessionOwner | None,
    cfg_settings: Settings,
    chk: InterviewCheckpointer,
) -> list[str] | None:
    """``None`` means single-tenant local mode; a list bounds what a cloud caller can read."""
    if not cfg_settings.session_ownership_enforced:
        return None
    assert identity is not None  # required by require_session_identity above
    return chk.list_session_ids_for_owner(identity, limit=500)


@router.get("", response_model=TraceListResponse)
async def list_traces(
    session_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    service: TraceService = Depends(get_trace_service),
    cfg_settings: Settings = Depends(get_settings),
    chk: InterviewCheckpointer = Depends(get_checkpointer),
    identity: SessionOwner | None = Depends(require_session_identity),
) -> TraceListResponse:
    """Lists execution traces the caller may see, off the event loop."""
    owned = _owned_session_ids(identity, cfg_settings, chk)
    if session_id:
        if owned is not None:
            authorize_session_or_403(
                chk,
                session_id,
                owner=identity,
                cfg_settings=cfg_settings,
                write=False,
            )
        return await asyncio.to_thread(
            service.list_traces,
            session_id=session_id,
            status=status,
            limit=limit,
            offset=offset,
        )
    return await asyncio.to_thread(
        service.list_traces,
        session_id=None,
        status=status,
        limit=limit,
        offset=offset,
        session_ids=owned,
    )


@router.get("/stats")
async def get_trace_stats(
    service: TraceService = Depends(get_trace_service),
    cfg_settings: Settings = Depends(get_settings),
    chk: InterviewCheckpointer = Depends(get_checkpointer),
    identity: SessionOwner | None = Depends(require_session_identity),
) -> dict[str, Any]:
    """Returns aggregated latency, token usage and error statistics for owned sessions."""
    owned = _owned_session_ids(identity, cfg_settings, chk)
    return await asyncio.to_thread(service.get_trace_stats, session_ids=owned)


@router.get("/{trace_id}")
async def get_trace(
    trace_id: str,
    service: TraceService = Depends(get_trace_service),
    cfg_settings: Settings = Depends(get_settings),
    chk: InterviewCheckpointer = Depends(get_checkpointer),
    identity: SessionOwner | None = Depends(require_session_identity),
) -> dict[str, Any]:
    """Retrieves full trace details, after checking the session that produced it."""
    trace = await asyncio.to_thread(service.get_trace, trace_id)
    if cfg_settings.session_ownership_enforced:
        authorize_session_or_403(
            chk,
            str(trace.get("session_id") or ""),
            owner=identity,
            cfg_settings=cfg_settings,
            write=False,
        )
    return trace


@router.delete("", response_model=TraceClearResponse)
async def clear_traces(
    session_id: str | None = None,
    service: TraceService = Depends(get_trace_service),
    cfg_settings: Settings = Depends(get_settings),
    chk: InterviewCheckpointer = Depends(get_checkpointer),
    identity: SessionOwner | None = Depends(require_session_identity),
) -> TraceClearResponse:
    """Clears traces for the caller's sessions; local mode keeps the global purge."""
    owned = _owned_session_ids(identity, cfg_settings, chk)
    if session_id:
        if owned is not None:
            authorize_session_or_403(
                chk,
                session_id,
                owner=identity,
                cfg_settings=cfg_settings,
                write=True,
            )
        return await asyncio.to_thread(service.clear_traces, session_id=session_id)
    if owned is None:
        return await asyncio.to_thread(service.clear_traces)
    return await asyncio.to_thread(service.clear_traces, session_ids=owned)
