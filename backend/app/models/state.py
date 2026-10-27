from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AgentId = Literal["moderator", "analyst", "architect", "skeptic", "hiring_manager"]
Stage = Literal["CLARIFYING", "HIGH_LEVEL", "DEEP_DIVE", "WRAP_UP"]


class RequirementsState(BaseModel):
    functional: list[str] = Field(default_factory=list)
    nonFunctional: list[str] = Field(default_factory=list)
    scaleEstimates: list[str] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    rubric: str
    quote: str
    turn: int


class ScorecardDraft(BaseModel):
    evidence: list[EvidenceItem] = Field(default_factory=list)


class ScorecardDimension(BaseModel):
    score: int = Field(default=3, ge=1, le=5)
    weight: int = 25
    feedback: str = ""


class ScorecardResult(BaseModel):
    total_score: int = 0
    belt: str = "white"
    status: str = "complete"  # "complete" | "provisional"
    dimensions: dict[str, ScorecardDimension] = Field(default_factory=dict)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)


class ChatMessage(BaseModel):
    role: str = "assistant"  # "user", "assistant", "system"
    sender: str = "analyst"  # "candidate", "moderator", "analyst", etc.
    content: str = ""
    timestamp: str = ""


class InterviewState(BaseModel):
    problem: str = "url-shortener"
    stage: Stage = "CLARIFYING"
    turnCount: int = 1
    requirements: RequirementsState = Field(default_factory=RequirementsState)
    whiteboard: str = ""
    componentsMentioned: list[str] = Field(default_factory=list)
    unresolvedQuestions: list[str] = Field(default_factory=list)
    activeScenario: str | None = None
    stuckCounter: int = 0
    speakingTurns: dict[AgentId, int] = Field(
        default_factory=lambda: {
            "moderator": 0,
            "analyst": 1,
            "architect": 0,
            "skeptic": 0,
            "hiring_manager": 0,
        }
    )
    scorecardDraft: ScorecardDraft = Field(default_factory=ScorecardDraft)
    finalScorecard: ScorecardResult | None = None
    lastSpeaker: AgentId = "analyst"
    messages: list[ChatMessage] = Field(default_factory=list)
    exitCriteria: dict[str, bool] = Field(default_factory=dict)


class StartInterviewRequest(BaseModel):
    problem: str = "url-shortener"


class StartInterviewResponse(BaseModel):
    session_id: str
    message: str
    state: InterviewState


class TurnRequest(BaseModel):
    session_id: str
    user_message: str
    whiteboard: str | None = None


class TurnResponse(BaseModel):
    session_id: str
    speaker: AgentId
    response: str
    state: InterviewState
