"""API endpoints for interview sparring lifecycle and session resumption.

Every session-scoped route funnels through :func:`_authorize`, which is the only place
that decides whether the caller owns the session. Cloud requests must carry a user
access token or a guest token; a valid share token is accepted for reads only.
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from designdojo.config import Settings
from designdojo.core.credentials import RequestCredentials
from designdojo.core.dependencies import (
    authorize_session_or_403,
    get_interview_service,
    get_object_storage_dep,
    get_request_credentials,
    get_session_identity,
    get_settings,
    require_account_identity,
)
from designdojo.core.object_storage import (
    ImageTooLargeError,
    InvalidImageError,
    ObjectStorage,
    decode_image_data_url,
    media_type_for_attachment_id,
    new_attachment_id,
    object_key_for,
    sanitize_attachment_name,
    validate_image_bytes,
)
from designdojo.core.rate_limiter import PacerConfig, free_tier_rate_limiter, usage_subject
from designdojo.core.session_access import (
    SessionAccess,
    SessionOwner,
    guest_owner_for_start,
    hash_share_token,
    new_share_token,
    share_expiry,
)
from designdojo.core.usage_store import UsageDecision
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import (
    ImageAttachment,
    ImageAttachmentRef,
    StartInterviewRequest,
    StartInterviewResponse,
    TurnRequest,
    TurnResponse,
)
from designdojo.schemas.observability import (
    InterviewSessionResponse,
    RewindRequest,
    SessionListResponse,
    SessionLookupRequest,
    SessionMetadataResponse,
    SharedScorecardDimension,
    SharedScorecardEvidence,
    SharedScorecardResponse,
    UpdateSessionRequest,
    UsageResponse,
)
from designdojo.services.interview_service import InterviewService
from designdojo.services.turn_stream import stream_turn_events

logger = logging.getLogger(__name__)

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
    identity: SessionOwner | None,
    *,
    bucket: str,
    limit_per_hour: int,
    token_limit_per_hour: int = 0,
    pacer: PacerConfig | None = None,
    global_pacer: PacerConfig | None = None,
) -> UsageDecision | None:
    """Records a Free Tier hit (HTTP 429 propagates) unless the request is BYOK."""
    if _uses_free_tier(cfg_settings, credentials):
        return free_tier_rate_limiter.check_and_record(
            bucket=bucket,
            subject=usage_subject(identity, request),
            limit_per_hour=limit_per_hour,
            token_limit_per_hour=token_limit_per_hour,
            pacer=pacer,
            global_pacer=global_pacer,
        )
    return None


def _enforce_free_tier_turn(
    cfg_settings: Settings,
    credentials: RequestCredentials | None,
    request: Request,
    identity: SessionOwner | None,
) -> UsageDecision | None:
    """Enforces hourly turn/token budgets plus per-subject and global GCRA turn pacers."""
    return _enforce_free_tier(
        cfg_settings,
        credentials,
        request,
        identity,
        bucket="turns",
        limit_per_hour=cfg_settings.free_tier_turns_per_hour,
        token_limit_per_hour=int(cfg_settings.free_tier_tokens_per_hour),
        pacer=PacerConfig(
            burst=cfg_settings.free_tier_turn_pacer_burst,
            interval_seconds=cfg_settings.free_tier_turn_pacer_interval_seconds,
        ),
        global_pacer=PacerConfig(
            burst=cfg_settings.global_llm_pacer_burst,
            interval_seconds=cfg_settings.global_llm_pacer_interval_seconds,
            subject="global:llm",
            bucket="turns",
            global_scope=True,
        ),
    )


def _record_turn_tokens(
    response: TurnResponse,
    cfg_settings: Settings,
    credentials: RequestCredentials | None,
    request: Request,
    identity: SessionOwner | None,
) -> None:
    """Adds the turn's real token spend to the durable hourly counter."""
    if not _uses_free_tier(cfg_settings, credentials):
        return
    metrics = (response.state.route or {}).get("turn_metrics")
    if not isinstance(metrics, dict):
        return
    tokens = int(metrics.get("total_tokens") or 0)
    if tokens > 0:
        free_tier_rate_limiter.record(
            bucket="tokens",
            subject=usage_subject(identity, request),
            amount=tokens,
        )


def _authorize(
    service: InterviewService,
    session_id: str,
    *,
    owner: SessionOwner | None,
    cfg_settings: Settings,
    write: bool,
    share_token: str | None = None,
) -> SessionAccess:
    """Authorizes one request against the session's owner (uniform 403 on failure)."""
    return authorize_session_or_403(
        service.checkpointer,
        session_id,
        owner=owner,
        cfg_settings=cfg_settings,
        write=write,
        share_token=share_token,
    )


async def _materialize_turn_attachments(
    session_id: str,
    payload: TurnRequest,
    storage: ObjectStorage,
    max_bytes: int,
) -> TurnRequest:
    """Replaces inline data URLs with stored attachment refs before a turn runs.

    Pre-uploaded ``attachment_id`` items only need their canonical key and media type
    resolved, so the client never has to re-send image bytes with the turn.
    """
    if not payload.attachments:
        return payload

    materialized: list[ImageAttachment] = []
    for item in payload.attachments:
        if item.attachment_id:
            try:
                key = object_key_for(session_id, item.attachment_id)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            size_bytes = item.size_bytes
            if size_bytes is None:
                # Pre-uploaded refs may omit the size; the store is the source of truth.
                stored = await asyncio.to_thread(storage.get_bytes, key)
                size_bytes = len(stored) if stored is not None else None
            materialized.append(
                ImageAttachment(
                    name=item.name,
                    media_type=media_type_for_attachment_id(item.attachment_id),
                    attachment_id=item.attachment_id,
                    object_key=key,
                    size_bytes=size_bytes,
                    data_url=None,
                )
            )
            continue

        data_url = item.data_url or ""
        try:
            raw, media_type, ext = decode_image_data_url(data_url, max_bytes=max_bytes)
        except ImageTooLargeError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except InvalidImageError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        attachment_id = new_attachment_id(ext)
        try:
            key = object_key_for(session_id, attachment_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await asyncio.to_thread(storage.put_bytes, key, raw, media_type)
        materialized.append(
            ImageAttachment(
                name=sanitize_attachment_name(item.name, ext),
                media_type=media_type,
                attachment_id=attachment_id,
                object_key=key,
                size_bytes=len(raw),
                data_url=None,
            )
        )

    return payload.model_copy(update={"attachments": materialized})


@router.post("/start", response_model=StartInterviewResponse)
async def start_interview(
    payload: StartInterviewRequest,
    request: Request,
    response: Response,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    credentials: RequestCredentials | None = Depends(get_request_credentials),
    identity: SessionOwner | None = Depends(get_session_identity),
) -> StartInterviewResponse:
    """Initializes a new interview session and checkpoints the opening state.

    Cloud guests receive a signed ``guest_token`` that owns the session; signed-in users
    own it via their access token and local installs stay ownerless.
    """
    quota = None
    if payload.demo_stage is None:
        quota = _enforce_free_tier(
            cfg_settings,
            credentials,
            request,
            identity,
            bucket="sessions",
            limit_per_hour=cfg_settings.free_tier_sessions_per_hour,
        )
    owner, guest_token = guest_owner_for_start(identity, cfg_settings)
    result = await service.astart_interview(
        payload.problem,
        target_belt=payload.target_belt,
        demo_stage=payload.demo_stage,
        owner=owner,
    )
    if guest_token:
        result = result.model_copy(update={"guest_token": guest_token})
    if quota is not None:
        response.headers.update(quota.headers())
    return result


@router.post("/turn", response_model=TurnResponse)
async def submit_turn(
    payload: TurnRequest,
    request: Request,
    response: Response,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    credentials: RequestCredentials | None = Depends(get_request_credentials),
    identity: SessionOwner | None = Depends(get_session_identity),
    storage: ObjectStorage = Depends(get_object_storage_dep),
) -> TurnResponse:
    """Processes a user turn off the event loop with request-scoped BYOK credentials."""
    _authorize(
        service,
        payload.session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=True,
    )
    payload = await _materialize_turn_attachments(
        payload.session_id,
        payload,
        storage,
        cfg_settings.object_storage_max_bytes,
    )
    quota: UsageDecision | None = None
    if not service.is_demo_session(payload.session_id):
        quota = _enforce_free_tier_turn(cfg_settings, credentials, request, identity)
    result = await service.asubmit_turn(payload, credentials=credentials)
    _record_turn_tokens(result, cfg_settings, credentials, request, identity)
    if quota is not None:
        response.headers.update(quota.headers())
    return result


@router.post("/{session_id}/turns/stream")
async def stream_turn(
    session_id: str,
    payload: TurnRequest,
    request: Request,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    credentials: RequestCredentials | None = Depends(get_request_credentials),
    identity: SessionOwner | None = Depends(get_session_identity),
    storage: ObjectStorage = Depends(get_object_storage_dep),
) -> StreamingResponse:
    """Streams a turn as SSE: agent status, post-guard token deltas, then done."""
    if payload.session_id != session_id:
        raise HTTPException(
            status_code=400,
            detail="session_id in the body must match the path session_id.",
        )
    # Authorize before opening the stream: a status code cannot be changed mid-SSE.
    _authorize(
        service,
        session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=True,
    )
    # Materialize attachments now, while a 400/413 is still expressible as a status.
    payload = await _materialize_turn_attachments(
        session_id,
        payload,
        storage,
        cfg_settings.object_storage_max_bytes,
    )
    is_demo = service.is_demo_session(payload.session_id)
    quota: UsageDecision | None = None
    if not is_demo:
        quota = _enforce_free_tier_turn(cfg_settings, credentials, request, identity)

    quota_remaining: int | None = None
    token_subject: str | None = None
    if not is_demo and _uses_free_tier(cfg_settings, credentials):
        token_subject = usage_subject(identity, request)
        quota_remaining = quota.remaining if quota is not None else None

    stream_headers = {
        "Cache-Control": "no-cache, no-store, no-transform",
        "X-Accel-Buffering": "no",
    }
    if quota is not None:
        stream_headers.update(quota.headers())

    return StreamingResponse(
        stream_turn_events(
            service=service,
            payload=payload,
            credentials=credentials,
            request=request,
            quota_remaining=quota_remaining,
            usage_subject=token_subject,
        ),
        media_type="text/event-stream; charset=utf-8",
        headers=stream_headers,
    )


@router.get("/sessions", response_model=SessionListResponse)
async def list_interview_sessions(
    limit: int = 50,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(require_account_identity),
) -> SessionListResponse:
    """Lists the caller's sessions for signed-in accounts; local single-tenant mode is unscoped.

    Guests may run an interview, but their history is account-only so a lost guest token
    cannot expose old runs; guests receive 403 here and use the current session directly.
    """
    owner = identity if cfg_settings.session_ownership_enforced else None
    return await service.alist_sessions(limit=limit, owner=owner)


@router.post("/sessions/lookup", response_model=SessionListResponse)
async def lookup_interview_sessions(
    payload: SessionLookupRequest,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(require_account_identity),
) -> SessionListResponse:
    """Fetches summaries only for the caller's session ids; foreign ids are filtered out."""
    owner = identity if cfg_settings.session_ownership_enforced else None
    return await service.alist_sessions(session_ids=payload.session_ids, owner=owner)


@router.get("/usage", response_model=UsageResponse)
async def get_usage(
    request: Request,
    cfg_settings: Settings = Depends(get_settings),
    credentials: RequestCredentials | None = Depends(get_request_credentials),
    identity: SessionOwner | None = Depends(get_session_identity),
) -> UsageResponse:
    """Returns server-truth quota for the current subject (user, guest or IP)."""
    free_tier = cfg_settings.deployment_mode == "cloud"
    exempt = free_tier and not _uses_free_tier(cfg_settings, credentials)
    snapshot = free_tier_rate_limiter.snapshot(
        subject=usage_subject(identity, request)
    )
    turns_limit = max(0, int(cfg_settings.free_tier_turns_per_hour))
    sessions_limit = max(0, int(cfg_settings.free_tier_sessions_per_hour))
    tokens_limit = max(0, int(cfg_settings.free_tier_tokens_per_hour))
    return UsageResponse(
        free_tier=free_tier,
        exempt=exempt,
        reset_at=snapshot.reset_at,
        turns_limit=turns_limit,
        turns_used=snapshot.turns_used,
        turns_remaining=max(0, turns_limit - snapshot.turns_used),
        sessions_limit=sessions_limit,
        sessions_used=snapshot.sessions_used,
        sessions_remaining=max(0, sessions_limit - snapshot.sessions_used),
        tokens_limit=tokens_limit,
        tokens_used=snapshot.tokens_used,
        tokens_remaining=(
            max(0, tokens_limit - snapshot.tokens_used) if tokens_limit > 0 else None
        ),
    )


@router.post(
    "/{session_id}/attachments",
    status_code=201,
    response_model=ImageAttachmentRef,
)
async def upload_attachment(
    session_id: str,
    request: Request,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(get_session_identity),
    storage: ObjectStorage = Depends(get_object_storage_dep),
) -> ImageAttachmentRef:
    """Stores one raw PNG/JPEG/WebP diagram and returns its reference.

    The body is the image itself; ``X-Attachment-Name`` carries the display name.
    Bytes are validated by magic number, never by the client's content type.
    """
    _authorize(
        service,
        session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=True,
    )
    if service.checkpointer.get_latest_state(session_id) is None:
        raise HTTPException(
            status_code=404,
            detail=f"Interview session '{session_id}' not found.",
        )

    max_bytes = max(1, int(cfg_settings.object_storage_max_bytes))
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Images must be at most {max_bytes} bytes.",
        )

    raw = await request.body()
    try:
        media_type, ext = validate_image_bytes(raw, max_bytes=max_bytes)
    except ImageTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except InvalidImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    attachment_id = new_attachment_id(ext)
    try:
        key = object_key_for(session_id, attachment_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await asyncio.to_thread(storage.put_bytes, key, raw, media_type)

    return ImageAttachmentRef(
        name=sanitize_attachment_name(
            request.headers.get("x-attachment-name"), ext
        ),
        media_type=media_type,
        attachment_id=attachment_id,
        object_key=key,
        size_bytes=len(raw),
    )


@router.get("/{session_id}/attachments/{attachment_id}")
async def download_attachment(
    session_id: str,
    attachment_id: str,
    share_token: str | None = Query(default=None, max_length=512),
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(get_session_identity),
    storage: ObjectStorage = Depends(get_object_storage_dep),
) -> Response:
    """Streams one stored diagram back; a valid share token grants read-only access."""
    _authorize(
        service,
        session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=False,
        share_token=share_token,
    )
    try:
        key = object_key_for(session_id, attachment_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    raw = await asyncio.to_thread(storage.get_bytes, key)
    if raw is None:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    return Response(
        content=raw,
        media_type=media_type_for_attachment_id(attachment_id),
        headers={
            "Cache-Control": "private, no-store",
            "Vary": "Authorization",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/shared/{token}", response_model=SharedScorecardResponse)
async def get_shared_scorecard(
    token: str,
    service: InterviewService = Depends(get_interview_service),
) -> SharedScorecardResponse:
    """Public read-only scorecard for one unexpired share token."""
    session_id = service.checkpointer.get_session_id_by_share_token(
        hash_share_token(token)
    )
    if not session_id:
        raise HTTPException(
            status_code=404,
            detail="This share link is invalid or has expired.",
        )

    state = service.checkpointer.get_latest_state(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Scorecard not found.")
    scorecard = state.finalScorecard
    if scorecard is None:
        raise HTTPException(
            status_code=409,
            detail="This scorecard is not finished yet.",
        )

    try:
        title = str(ProblemLoader.load_problem(state.problem).get("title") or state.problem)
    except Exception:
        title = state.problem.replace("-", " ").replace("_", " ").title()

    return SharedScorecardResponse(
        kata=state.problem,
        title=title,
        belt=scorecard.belt,
        total_score=scorecard.total_score,
        status=scorecard.status,
        dimensions={
            key: SharedScorecardDimension(
                score=dimension.score,
                weight=dimension.weight,
                feedback=dimension.feedback,
            )
            for key, dimension in scorecard.dimensions.items()
        },
        strengths=list(scorecard.strengths),
        weaknesses=list(scorecard.weaknesses),
        evidence=[
            SharedScorecardEvidence(
                rubric=item.rubric,
                turn=item.turn,
                quote=item.quote,
            )
            for item in scorecard.evidence
        ],
    )


@router.get("/{session_id}", response_model=InterviewSessionResponse)
async def get_interview_state(
    session_id: str,
    share_token: str | None = Query(default=None, max_length=512),
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(get_session_identity),
) -> InterviewSessionResponse:
    """Retrieves the latest checkpoint; a valid share token grants read-only access."""
    _authorize(
        service,
        session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=False,
        share_token=share_token,
    )
    return await service.aget_interview_session(session_id)


@router.patch("/{session_id}", response_model=SessionMetadataResponse)
async def update_interview_session(
    session_id: str,
    payload: UpdateSessionRequest,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(get_session_identity),
) -> SessionMetadataResponse:
    """Renames and/or pins one session; only the owner may change it (#36)."""
    _authorize(
        service,
        session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=True,
    )
    fields = payload.model_fields_set
    return await service.aupdate_session_metadata(
        session_id,
        set_title="title" in fields,
        title=payload.title,
        pinned=payload.pinned if "pinned" in fields else None,
    )


@router.post("/{session_id}/rewind", response_model=InterviewSessionResponse)
async def rewind_interview_session(
    session_id: str,
    payload: RewindRequest,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(get_session_identity),
) -> InterviewSessionResponse:
    """Discards turns after a chosen candidate turn and restores the state before it."""
    _authorize(
        service,
        session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=True,
    )
    return await service.arewind_session(session_id, payload.turn_count)


@router.post("/{session_id}/share")
async def create_share_link(
    session_id: str,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(get_session_identity),
) -> dict[str, str]:
    """Creates or rotates a read-only share link; only the owner may do this."""
    _authorize(
        service,
        session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=True,
    )
    plaintext, token_hash = new_share_token()
    expires_at = share_expiry(cfg_settings)
    updated = service.checkpointer.set_session_share(
        session_id,
        token_hash=token_hash,
        expires_at=expires_at,
    )
    if updated == 0:
        raise HTTPException(
            status_code=404,
            detail=f"Interview session '{session_id}' not found.",
        )
    return {
        "session_id": session_id,
        "share_token": plaintext,
        "expires_at": expires_at,
    }


@router.delete("/{session_id}/share", status_code=204)
async def revoke_share_link(
    session_id: str,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(get_session_identity),
) -> Response:
    """Revokes the share link; only the owner may do this."""
    _authorize(
        service,
        session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=True,
    )
    service.checkpointer.clear_session_share(session_id)
    return Response(status_code=204)


@router.post("/{session_id}/compact")
async def compact_interview_memory(
    session_id: str,
    prune_checkpoints: bool = False,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(get_session_identity),
) -> dict[str, object]:
    """Clears stale refetchable tool outputs and compacts older dialogue into rolling memory."""
    _authorize(
        service,
        session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=True,
    )
    return await service.acompact_session_memory(
        session_id=session_id,
        prune_checkpoints=prune_checkpoints,
    )


@router.delete("/{session_id}")
async def delete_interview_session(
    session_id: str,
    service: InterviewService = Depends(get_interview_service),
    cfg_settings: Settings = Depends(get_settings),
    identity: SessionOwner | None = Depends(get_session_identity),
    storage: ObjectStorage = Depends(get_object_storage_dep),
) -> dict[str, object]:
    """Permanently purges local checkpoints and observability traces for a session (EC-020)."""
    _authorize(
        service,
        session_id,
        owner=identity,
        cfg_settings=cfg_settings,
        write=True,
    )
    result = await service.adelete_session(session_id)
    # Best effort: a storage hiccup must never block deleting the session itself.
    try:
        await asyncio.to_thread(storage.delete_prefix, f"sessions/{session_id}/")
    except Exception:  # noqa: BLE001 - orphaned bytes are pruned out of band
        logger.warning(
            "Failed to purge stored attachments for session %s", session_id, exc_info=True
        )
    return result
