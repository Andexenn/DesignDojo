"""API endpoints for interview sparring lifecycle and session resumption."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from designdojo.config import Settings
from designdojo.core.credentials import RequestCredentials
from designdojo.core.dependencies import (
    get_interview_service,
    get_request_credentials,
    get_settings,
)
from designdojo.core.rate_limiter import extract_client_ip, free_tier_rate_limiter
from designdojo.models.state import (
    StartInterviewRequest,
    StartInterviewResponse,
    TurnRequest,
    TurnResponse,
)
from designdojo.schemas.observability import (
    InterviewSessionResponse,
    SessionListResponse,
    SessionLookupRequest,
)
from designdojo.services.interview_service import InterviewService
from designdojo.services.turn_stream import stream_turn_events

router = APIRouter(prefix="/interview", tags=["Interview"])


def _uses_free_tier(
    cfg_settings: Settings,
    credentials: RequestCredentials | None,
) -> bool:
    """True when the request draws on the server-funded Cloud Free Tier budget."""
    return cfg_settings.deployment_mode == "cloud" and not (
        credentials and credentials.use_byok
    )


def _enforce_free_tier(
    cfg_settings: Settings,
    credentials: RequestCredentials | None,
    request: Request,
    *,
    bucket: str,
    limit_per_hour: int,
) -> None:
    """Records a Free Tier hit (HTTP 429 propagates) unless the request is BYOK."""
    if _uses_free_tier(cfg_settings, credentials):
        free_tier_rate_limiter.check_and_record(
            bucket=bucket,
            client_ip=extract_client_ip(request),
            limit_per_hour=limit_per_hour,
        )


@router.post("/start", response_model=StartInterviewResponse)
async def start_interview(
    payload: StartInterviewRequest,
    request: Request,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    credentials: RequestCredentials | None = Depends(get_request_credentials),
) -> StartInterviewResponse:
    """Initializes a new interview session and checkpoints the opening state."""
    if payload.demo_stage is None:
        _enforce_free_tier(
            cfg_settings,
            credentials,
            request,
            bucket="sessions",
            limit_per_hour=cfg_settings.free_tier_sessions_per_hour,
        )
    return await service.astart_interview(
        payload.problem,
        target_belt=payload.target_belt,
        demo_stage=payload.demo_stage,
    )


@router.post("/turn", response_model=TurnResponse)
async def submit_turn(
    payload: TurnRequest,
    request: Request,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    credentials: RequestCredentials | None = Depends(get_request_credentials),
) -> TurnResponse:
    """Processes a user turn off the event loop with request-scoped BYOK credentials."""
    if not service.is_demo_session(payload.session_id):
        _enforce_free_tier(
            cfg_settings,
            credentials,
            request,
            bucket="turns",
            limit_per_hour=cfg_settings.free_tier_turns_per_hour,
        )
    return await service.asubmit_turn(payload, credentials=credentials)


@router.post("/{session_id}/turns/stream")
async def stream_turn(
    session_id: str,
    payload: TurnRequest,
    request: Request,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    credentials: RequestCredentials | None = Depends(get_request_credentials),
) -> StreamingResponse:
    """Streams a turn as SSE: agent status, post-guard token deltas, then done."""
    if payload.session_id != session_id:
        raise HTTPException(
            status_code=400,
            detail="session_id in the body must match the path session_id.",
        )
    is_demo = service.is_demo_session(payload.session_id)
    if not is_demo:
        _enforce_free_tier(
            cfg_settings,
            credentials,
            request,
            bucket="turns",
            limit_per_hour=cfg_settings.free_tier_turns_per_hour,
        )

    quota_remaining: int | None = None
    if not is_demo and _uses_free_tier(cfg_settings, credentials):
        quota_remaining = free_tier_rate_limiter.remaining(
            bucket="turns",
            client_ip=extract_client_ip(request),
            limit_per_hour=cfg_settings.free_tier_turns_per_hour,
        )

    return StreamingResponse(
        stream_turn_events(
            service=service,
            payload=payload,
            credentials=credentials,
            request=request,
            quota_remaining=quota_remaining,
        ),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-store, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sessions", response_model=SessionListResponse)
async def list_interview_sessions(
    limit: int = 50,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
) -> SessionListResponse:
    """Lists persisted sessions in local mode; returns empty in multi-user cloud mode."""
    if cfg_settings.deployment_mode == "cloud":
        return SessionListResponse(sessions=[])
    return await service.alist_sessions(limit=limit)


@router.post("/sessions/lookup", response_model=SessionListResponse)
async def lookup_interview_sessions(
    payload: SessionLookupRequest,
    service: InterviewService = Depends(get_interview_service),
) -> SessionListResponse:
    """Fetches live session summaries only for session IDs already owned by the client."""
    return await service.alist_sessions(session_ids=payload.session_ids)


@router.get("/{session_id}", response_model=InterviewSessionResponse)
async def get_interview_state(
    session_id: str,
    service: InterviewService = Depends(get_interview_service),
) -> InterviewSessionResponse:
    """Retrieves the latest checkpoint for session resumption."""
    return await service.aget_interview_session(session_id)


@router.post("/{session_id}/compact")
async def compact_interview_memory(
    session_id: str,
    prune_checkpoints: bool = False,
    service: InterviewService = Depends(get_interview_service),
) -> dict[str, object]:
    """Clears stale refetchable tool outputs and compacts older dialogue into rolling memory."""
    return await service.acompact_session_memory(
        session_id=session_id,
        prune_checkpoints=prune_checkpoints,
    )


@router.delete("/{session_id}")
async def delete_interview_session(
    session_id: str,
    service: InterviewService = Depends(get_interview_service),
) -> dict[str, object]:
    """Permanently purges local checkpoints and observability traces for a session (EC-020)."""
    return await service.adelete_session(session_id)
