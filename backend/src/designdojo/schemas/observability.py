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


class RewindRequest(BaseModel):
    """Rewind to a candidate turn; turn 1 is the opening prompt and cannot be re-answered."""

    turn_count: int = Field(ge=2)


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
    pinned: bool = False


class UpdateSessionRequest(BaseModel):
    """Rename and/or pin a session; an explicit null title resets it to the kata title."""

    title: str | None = Field(default=None, max_length=160)
    pinned: bool | None = None


class SessionMetadataResponse(BaseModel):
    session_id: str
    title: str
    pinned: bool = False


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


class SharedScorecardDimension(BaseModel):
    score: int
    weight: int
    feedback: str


class SharedScorecardEvidence(BaseModel):
    rubric: str
    turn: int
    quote: str


class SharedScorecardResponse(BaseModel):
    """Public, token-scoped scorecard; never includes transcript or trace data."""

    kata: str
    title: str
    belt: str
    total_score: int
    status: str
    dimensions: dict[str, SharedScorecardDimension] = Field(default_factory=dict)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    evidence: list[SharedScorecardEvidence] = Field(default_factory=list)


class SessionLookupRequest(BaseModel):
    session_ids: list[str] = Field(default_factory=list, max_length=50)
