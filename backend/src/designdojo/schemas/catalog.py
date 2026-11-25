"""Pydantic schemas for problem kata catalog."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ProblemDetail(BaseModel):
    id: str
    title: str
    belt: str = "white"
    belt_range: dict[str, str] = Field(
        default_factory=lambda: {"floor": "white", "ceiling": "black"}
    )
    floor_belt: str = "white"
    ceiling_belt: str = "black"
    difficulty: str = "medium"
    prompt: str = ""
    canonical_architecture: str = ""


class ProblemListResponse(BaseModel):
    problems: list[str] = Field(default_factory=list)
    details: list[ProblemDetail] = Field(default_factory=list)
