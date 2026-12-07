from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from designdojo.constants.architecture import CORE_COVERAGE_TOPICS
from designdojo.constants.interview import make_speaking_turns

AgentId = Literal["moderator", "analyst", "architect", "skeptic", "hiring_manager"]
Stage = Literal["CLARIFYING", "HIGH_LEVEL", "DEEP_DIVE", "WRAP_UP"]
TurnAction = Literal["chat", "request_wrap_up", "confirm_provisional", "advance_stage"]


class RequirementsState(BaseModel):
    functional: list[str] = Field(default_factory=list)
    nonFunctional: list[str] = Field(default_factory=list)
    scaleEstimates: list[str] = Field(default_factory=list)


class DesignDocItem(BaseModel):
    text: str
    turn: int = 0


class DesignDocApi(BaseModel):
    method: str
    path: str
    purpose: str = ""
    turn: int = 0


class DesignDocEntity(BaseModel):
    name: str
    fields: list[str] = Field(default_factory=list)
    relationships: list[str] = Field(default_factory=list)
    turn: int = 0


class DesignDocTradeoff(BaseModel):
    topic: str
    decision: str = ""
    turn: int = 0


class DesignDoc(BaseModel):
    """Engine-sourced live design document; sections only grow, never regress."""

    functional: list[DesignDocItem] = Field(default_factory=list)
    non_functional: list[DesignDocItem] = Field(default_factory=list)
    capacity: list[DesignDocItem] = Field(default_factory=list)
    apis: list[DesignDocApi] = Field(default_factory=list)
    data_model: list[DesignDocEntity] = Field(default_factory=list)
    tradeoffs: list[DesignDocTradeoff] = Field(default_factory=list)
    updated_at_turn: int = 0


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
    app_version: str = ""
    problem_hash: str = ""
    dimensions: dict[str, ScorecardDimension] = Field(default_factory=dict)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)


class GraphNode(BaseModel):
    id: str
    label: str
    category: str = "service"  # "client", "lb", "service", "cache", "database", "queue"


class GraphEdge(BaseModel):
    source: str
    target: str
    label: str = ""


class WhiteboardGraph(BaseModel):
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)


class ToolExecutionRecord(BaseModel):
    tool: str
    caller: str
    args: dict[str, Any] = Field(default_factory=dict)
    result: Any = None
    timestamp: str = ""
    turn: int = 0
    cleared: bool = False
    refetchable: bool = True


class MemoryState(BaseModel):
    """Compacted rolling memory for LLM prompts while preserving verbatim messages."""

    summary: str = ""
    compacted_up_to_index: int = 0
    compaction_count: int = 0
    cleared_tool_outputs: int = 0
    last_compacted_turn: int = 0


class CoverageTopic(BaseModel):
    topic: str  # "sharding", "caching", "failure", "replication", "consistency", "indexes"
    covered: bool = False
    turn_covered: int | None = None
    evidence_quote: str = ""


class ImageAttachmentRef(BaseModel):
    """Persisted pointer to a stored diagram; the bytes never enter a checkpoint."""

    name: str = Field(default="diagram", max_length=120)
    media_type: str = Field(default="image/png", max_length=64)
    attachment_id: str | None = Field(default=None, max_length=64)
    object_key: str | None = Field(default=None, max_length=256)
    size_bytes: int | None = Field(default=None, ge=0)


class ImageAttachment(ImageAttachmentRef):
    """One pasted/dropped image carried by a turn request.

    Either carries an inline ``data_url`` that the API materializes into object
    storage, or an ``attachment_id`` minted by the upload endpoint. Never stored
    in checkpoint state.
    """

    data_url: str | None = Field(default=None, min_length=16, max_length=8_000_000)

    @field_validator("media_type")
    @classmethod
    def _supported_type(cls, value: str) -> str:
        allowed = {"image/png", "image/jpeg", "image/webp"}
        if value not in allowed:
            raise ValueError(f"Unsupported image type '{value}'.")
        return value

    @field_validator("data_url")
    @classmethod
    def _image_data_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.startswith("data:image/"):
            raise ValueError("Attachment must be an image data URL.")
        return value

    @model_validator(mode="after")
    def _has_payload(self) -> ImageAttachment:
        if self.data_url is None and self.attachment_id is None:
            raise ValueError("Attachment requires either data_url or attachment_id.")
        return self


class ChatMessage(BaseModel):
    role: str = "assistant"  # "user", "assistant", "system"
    sender: str = "analyst"  # "candidate", "moderator", "analyst", etc.
    content: str = ""
    original_content: str | None = None
    timestamp: str = ""
    # Metadata only; image bytes stay out of checkpoints. Ingestion lands in #40/#41.
    attachments: list[ImageAttachmentRef] = Field(default_factory=list)


class InterviewState(BaseModel):
    problem: str = "url-shortener"
    stage: Stage = "CLARIFYING"
    turnCount: int = 1
    requirements: RequirementsState = Field(default_factory=RequirementsState)
    designDoc: DesignDoc = Field(default_factory=DesignDoc)
    whiteboard: str = ""
    whiteboardGraph: WhiteboardGraph = Field(default_factory=WhiteboardGraph)
    componentsMentioned: list[str] = Field(default_factory=list)
    unresolvedQuestions: list[str] = Field(default_factory=list)
    activeScenario: str | None = None
    stuckCounter: int = 0
    coverage: dict[str, CoverageTopic] = Field(default_factory=dict)
    # Canonical deep-dive checklist so the UI can show outstanding topics before
    # wrap-up. `coverage` only records topics once they are addressed (#33).
    coverage_topics: list[str] = Field(
        default_factory=lambda: list(CORE_COVERAGE_TOPICS)
    )
    toolCalls: list[ToolExecutionRecord] = Field(default_factory=list)
    speakingTurns: dict[AgentId, int] = Field(default_factory=make_speaking_turns)
    scorecardDraft: ScorecardDraft = Field(default_factory=ScorecardDraft)
    finalScorecard: ScorecardResult | None = None
    lastSpeaker: AgentId = "analyst"
    messages: list[ChatMessage] = Field(default_factory=list)
    exitCriteria: dict[str, bool] = Field(default_factory=dict)
    route: dict[str, Any] = Field(default_factory=dict)
    # Session-scoped parameterization & code-computed difficulty (belts attach to sessions)
    target_belt: str | None = None
    session_belt_floor: str = "white"
    session_belt_ceiling: str | None = None
    difficulty_score: float = 0.0
    canonical_survives: bool = True
    session_params: dict[str, Any] = Field(default_factory=dict)
    difficulty_breakdown: dict[str, Any] = Field(default_factory=dict)
    memory: MemoryState = Field(default_factory=MemoryState)
    # Stage-exit immutable snapshots, amendment log, and session cost ceilings (EC-014, EC-019)
    stageExitSnapshots: dict[str, dict[str, Any]] = Field(default_factory=dict)
    requirementAmendments: list[dict[str, Any]] = Field(default_factory=list)
    sessionTokensUsed: int = 0
    budgetDegraded: bool = False
    # Demo-only: the fixture stage this session was seeded from (None = real session)
    demo_stage: str | None = None


class StartInterviewRequest(BaseModel):
    problem: str | None = "url-shortener"
    target_belt: str | None = None
    demo_stage: str | None = None



class StartInterviewResponse(BaseModel):
    session_id: str
    message: str
    state: InterviewState
    # Cloud guests get a signed identity token they must send as a Bearer token on
    # later requests; signed-in users and local installs get None.
    guest_token: str | None = None


class TurnRequest(BaseModel):
    session_id: str
    user_message: str = ""
    whiteboard: str | None = None
    client_turn_id: str | None = None
    action: TurnAction = "chat"
    # One image per turn; the bytes are accepted here and recorded as message
    # metadata. OCR/extraction is #40/#41.
    attachments: list[ImageAttachment] = Field(default_factory=list, max_length=1)
    # When set, re-runs this turn from its pre-turn checkpoint and replaces it
    # instead of appending a new turn. Only the latest turn is eligible.
    regenerate_turn: int | None = Field(default=None, ge=1)


class TurnResponse(BaseModel):
    session_id: str
    speaker: AgentId
    response: str
    state: InterviewState
