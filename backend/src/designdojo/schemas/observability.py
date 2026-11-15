"""Pydantic schemas for observability and session inspection endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from designdojo.models.state import InterviewState


class TraceListResponse(BaseModel):
    traces: list[dict[str, Any]] = Field(default_factory=list)
    count: int = 0


class TraceClearResponse(BaseModel):
    status: str = "cleared"
    deleted_count: int = 0


class InterviewSessionResponse(BaseModel):
    session_id: str
    state: InterviewState
    checkpoints: list[dict[str, Any]] = Field(default_factory=list)
