"""FastAPI dependency injection providers."""

from __future__ import annotations

from fastapi import Depends

from designdojo.config import Settings, settings
from designdojo.graph.checkpointer import InterviewCheckpointer, checkpointer
from designdojo.observability.store import LocalTraceStore, trace_store
from designdojo.services.catalog_service import CatalogService
from designdojo.services.config_service import ConfigService
from designdojo.services.interview_service import InterviewService
from designdojo.services.trace_service import TraceService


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
    chk: InterviewCheckpointer = Depends(get_checkpointer),
) -> InterviewService:
    """Provides InterviewService with injected checkpointer."""
    return InterviewService(checkpointer=chk)


def get_trace_service(
    store: LocalTraceStore = Depends(get_trace_store),
) -> TraceService:
    """Provides TraceService with injected trace store."""
    return TraceService(trace_store=store)
