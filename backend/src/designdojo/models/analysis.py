"""Structured TurnAnalysis models produced by the unified Slot-3 TurnAnalyzerWorker."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TurnIntent = Literal[
    "normal",
    "prompt_injection",
    "score_manipulation",
    "outsourcing",
    "stall",
    "early_exit",
    "confirm_provisional",
    "advance_stage",
    "scale_revision",
    "self_answered",
    "early_scorecard_request",
    "mid_interview_status",
]

SpeakerDomain = Literal["analyst", "architect", "skeptic", "hiring_manager", "neutral"]

RubricDimensionName = Literal[
    "requirements_gathering",
    "data_modeling",
    "scalability_reasoning",
    "trade_off_articulation",
]

ConflictKind = Literal[
    "consistency_collision",
    "basis_conflict",
    "stability_conflict",
    "canon_misconception",
]


class ExtractedScaleQuote(BaseModel):
    """Verbatim quantitative scale quote extracted from the candidate turn."""

    quote: str


class ExtractedRequirementItem(BaseModel):
    """Concise requirement label anchored to an exact verbatim candidate quote (HIR-002)."""

    label: str
    quote: str


class ExtractedRubricEvidence(BaseModel):
    """Semantic rubric evidence candidate verified against transcript quotes in pure Python."""

    rubric: RubricDimensionName
    quote: str
    is_articulated_tradeoff: bool = False


class DetectedConflict(BaseModel):
    """Architectural contradiction or canon conflict detected against active session rules."""

    kind: ConflictKind = "consistency_collision"
    req_a: str = ""
    req_b: str = ""
    summary: str = ""
    quote: str = ""


class TurnAnalysis(BaseModel):
    """Unified Slot-3 semantic analysis consumed by pure-code Moderator and workers."""

    intent: TurnIntent = "normal"
    speaker_domain: SpeakerDomain = "neutral"
    clarification_topics: list[str] = Field(default_factory=list)
    scale_estimates: list[ExtractedScaleQuote] = Field(default_factory=list)
    functional: list[ExtractedRequirementItem] = Field(default_factory=list)
    non_functional: list[ExtractedRequirementItem] = Field(default_factory=list)
    rubric_evidence: list[ExtractedRubricEvidence] = Field(default_factory=list)
    conflicts: list[DetectedConflict] = Field(default_factory=list)
    scale_revision_quote: str = ""
    source: Literal["offline", "llm"] = "offline"
    model: str = ""
    usage: dict[str, int] = Field(
        default_factory=lambda: {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
    )
