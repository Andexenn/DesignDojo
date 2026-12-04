"""FastAPI dependency injection providers."""

from __future__ import annotations

from designdojo.config import Settings, settings
from designdojo.core.credentials import RequestCredentials, extract_request_credentials
from designdojo.graph.checkpointer import InterviewCheckpointer, checkpointer
from designdojo.observability.store import LocalTraceStore, trace_store
from designdojo.services.auth_service import AuthService, auth_service
from designdojo.services.catalog_service import CatalogService
from designdojo.services.config_service import ConfigService
from designdojo.services.interview_service import InterviewService
from designdojo.services.trace_service import TraceService
from fastapi import Depends, Request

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


def get_request_credentials(
    request: Request,
    cfg_settings: Settings = Depends(get_settings),
) -> RequestCredentials | None:
    """FastAPI dependency extracting optional per-request BYOK credentials."""
    return extract_request_credentials(request, cfg_settings)
