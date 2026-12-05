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


class SessionSummaryItem(BaseModel):
    session_id: str
    problem_id: str
    kata: str = ""
    title: str = ""
    stage: str
    turn_count: int
    updated_at: str
    completed: bool = False
    score: int | None = None
    belt: str | None = None
    preview: str = ""
    message_count: int = 0


class SessionListResponse(BaseModel):
    sessions: list[SessionSummaryItem] = Field(default_factory=list)


class UsageResponse(BaseModel):
    """Server-truth free-tier usage for the current subject (issue #23)."""

    free_tier: bool
    exempt: bool
    reset_at: int
    turns_limit: int
    turns_used: int
    turns_remaining: int
    sessions_limit: int
    sessions_used: int
    sessions_remaining: int
    tokens_limit: int
    tokens_used: int
    tokens_remaining: int | None


class SessionLookupRequest(BaseModel):
    session_ids: list[str] = Field(default_factory=list, max_length=50)
