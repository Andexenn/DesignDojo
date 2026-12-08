"""FastAPI dependency injection providers."""

from __future__ import annotations

from designdojo.config import Settings, settings
from designdojo.core.auth import AuthTokenError
from designdojo.core.credentials import RequestCredentials, extract_request_credentials
from designdojo.core.object_storage import ObjectStorage, get_object_storage
from designdojo.core.session_access import (
    DENIED_DETAIL,
    AccessDenied,
    SessionAccess,
    SessionOwner,
    authorize_session,
    identity_from_token,
)
from designdojo.graph.checkpointer import InterviewCheckpointer, checkpointer
from designdojo.observability.store import LocalTraceStore, trace_store
from designdojo.services.auth_service import AuthService, auth_service
from designdojo.services.catalog_service import CatalogService
from designdojo.services.config_service import ConfigService
from designdojo.services.interview_service import InterviewService
from designdojo.services.trace_service import TraceService
from fastapi import Depends, HTTPException, Request

_default_interview_service = InterviewService(checkpointer=checkpointer)


def get_settings() -> Settings:
    """Returns application configuration settings."""
    return settings


def get_checkpointer() -> InterviewCheckpointer:
    """Returns the SQLite interview checkpointer."""
    return checkpointer


def get_trace_store() -> LocalTraceStore:
    """Returns the local SQLite observability trace store."""
    return trace_store


def get_object_storage_dep(
    cfg_settings: Settings = Depends(get_settings),
) -> ObjectStorage:
    """Returns the configured diagram attachment store (local disk or OCI S3)."""
    return get_object_storage(cfg_settings)


def get_config_service(
    cfg_settings: Settings = Depends(get_settings),
) -> ConfigService:
    """Provides ConfigService with injected settings."""
    return ConfigService(settings=cfg_settings)


def get_catalog_service() -> CatalogService:
    """Provides CatalogService."""
    return CatalogService()


def get_interview_service(
    request: Request,
    chk: InterviewCheckpointer = Depends(get_checkpointer),
) -> InterviewService:
    """Provides the app-scoped InterviewService singleton so per-session locks are shared."""
    app_svc: InterviewService | None = getattr(request.app.state, "interview_service", None)
    if app_svc is not None and app_svc.checkpointer is chk:
        return app_svc
    if chk is checkpointer:
        return _default_interview_service
    return InterviewService(checkpointer=chk)


def get_trace_service(
    store: LocalTraceStore = Depends(get_trace_store),
) -> TraceService:
    """Provides TraceService with injected trace store."""
    return TraceService(trace_store=store)


def get_auth_service() -> AuthService:
    """Returns the process-wide account service used by the cloud-only auth routes."""
    return auth_service


def get_session_identity(
    request: Request,
    cfg_settings: Settings = Depends(get_settings),
) -> SessionOwner | None:
    """Resolves the caller's user/guest identity from the bearer token.

    Returns ``None`` when no token is presented, and always in single-tenant local mode
    where sessions have no owner. A malformed or expired token is a 401 rather than a
    silent downgrade to anonymous.
    """
    if not cfg_settings.session_ownership_enforced:
        return None
    header = request.headers.get("authorization", "")
    scheme, _, raw_token = header.partition(" ")
    token = raw_token.strip()
    if not token:
        return None
    if scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Unsupported authorization scheme.")
    try:
        return identity_from_token(token, cfg_settings)
    except (AuthTokenError, ValueError) as exc:
        raise HTTPException(
            status_code=401, detail="Invalid or expired session token."
        ) from exc


def require_session_identity(
    identity: SessionOwner | None = Depends(get_session_identity),
    cfg_settings: Settings = Depends(get_settings),
) -> SessionOwner | None:
    """Requires an identity in cloud mode; local mode stays anonymous and single-tenant."""
    if cfg_settings.session_ownership_enforced and identity is None:
        raise HTTPException(status_code=403, detail=DENIED_DETAIL)
    return identity


def require_account_identity(
    identity: SessionOwner | None = Depends(get_session_identity),
    cfg_settings: Settings = Depends(get_settings),
) -> SessionOwner | None:
    """Requires a signed-in account for history surfaces (session list, traces).

    Guests may own the session they are currently running, but their history and
    traces are account-only so a lost/rotated guest token cannot expose old runs.
    Local single-tenant mode (no ownership) keeps the historical open behaviour.
    """
    if cfg_settings.session_ownership_enforced and (
        identity is None or identity.kind != "user"
    ):
        raise HTTPException(status_code=403, detail=DENIED_DETAIL)
    return identity


def authorize_session_or_403(
    chk: InterviewCheckpointer,
    session_id: str,
    *,
    owner: SessionOwner | None,
    cfg_settings: Settings,
    write: bool,
    share_token: str | None = None,
) -> SessionAccess:
    """Authorizes a session request and converts every denial into a uniform 403.

    A missing session, a foreign session and an unowned legacy session produce the same
    error, so responses cannot be used to probe which session ids exist.
    """
    try:
        return authorize_session(
            chk,
            session_id,
            owner=owner,
            share_token=share_token,
            write=write,
            cfg=cfg_settings,
        )
    except AccessDenied as exc:
        raise HTTPException(status_code=403, detail=exc.detail) from exc


def get_request_credentials(
    request: Request,
    cfg_settings: Settings = Depends(get_settings),
) -> RequestCredentials | None:
    """FastAPI dependency extracting optional per-request BYOK credentials."""
    return extract_request_credentials(request, cfg_settings)
