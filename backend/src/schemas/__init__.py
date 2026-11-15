"""Consolidated Pydantic schemas for DesignDojo."""

from app.schemas.catalog import ProblemDetail, ProblemListResponse
from app.schemas.config import ConfigResponse, ConfigUpdateRequest, ConfigUpdateResponse
from app.schemas.observability import (
    InterviewSessionResponse,
    TraceClearResponse,
    TraceListResponse,
)

__all__ = [
    "ConfigResponse",
    "ConfigUpdateRequest",
    "ConfigUpdateResponse",
    "InterviewSessionResponse",
    "ProblemDetail",
    "ProblemListResponse",
    "TraceClearResponse",
    "TraceListResponse",
]
