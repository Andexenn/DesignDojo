from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator


class SpanEvent(BaseModel):
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    name: str
    attributes: dict[str, Any] = Field(default_factory=dict)


class Span(BaseModel):
    span_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    trace_id: str
    parent_span_id: str | None = None
    name: str
    start_time: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    end_time: str | None = None
    duration_ms: float = 0.0
    status: str = "OK"  # "OK" | "ERROR"
    error_message: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    events: list[SpanEvent] = Field(default_factory=list)


class Trace(BaseModel):
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str
    turn_number: int = 1
    problem_id: str = "url-shortener"
    stage: str = "CLARIFYING"
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    duration_ms: float = 0.0
    status: str = "OK"  # "OK" | "ERROR"
    error_message: str | None = None

    # Summary metrics for fast queries & list views
    user_message: str = ""
    active_speaker: str = ""
    response_preview: str = ""
    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""
    provider: str = ""
    demo_session: bool = False

    # Nested waterfall spans
    spans: list[Span] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _compute_total_tokens(cls, data: Any) -> Any:
        if isinstance(data, dict):
            prompt = data.get("prompt_tokens", 0) or 0
            completion = data.get("completion_tokens", 0) or 0
            if not data.get("total_tokens"):
                data["total_tokens"] = prompt + completion
        return data
