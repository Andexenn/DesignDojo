from __future__ import annotations

import json
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import settings
from app.graph.builder import process_turn
from app.graph.checkpointer import checkpointer
from app.loaders.problem_loader import ProblemLoader
from app.models.state import (
    InterviewState,
    StartInterviewRequest,
    StartInterviewResponse,
    TurnRequest,
    TurnResponse,
)

app = FastAPI(
    title="DesignDojo API",
    description="Backend service for DesignDojo - The AI System Design Interview Panel",
    version="0.2.0",
)

# CORS configuration allowing frontend origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ConfigUpdateRequest(BaseModel):
    provider: str | None = None
    api_key: str | None = None
    model: str | None = None
    base_url: str | None = None


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/api/config")
async def get_config():
    """Returns current active provider and masked key status."""
    key = settings.openai_api_key or settings.anthropic_api_key or settings.gemini_api_key
    has_key = bool(key)
    masked = f"{key[:8]}...{key[-4:]}" if len(key) > 12 else ("configured" if key else "")
    return {
        "provider": settings.llm_provider,
        "model": settings.openai_model,
        "base_url": settings.openai_base_url,
        "has_key": has_key,
        "masked_key": masked,
    }


@app.post("/api/config")
async def update_config(payload: ConfigUpdateRequest):
    """Updates runtime provider credentials and persists to ~/.designdojo/config.json."""
    config_dir = Path.home() / ".designdojo"
    config_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = config_dir / "config.json"

    current: dict[str, str] = {}
    if cfg_path.exists():
        try:
            with open(cfg_path, encoding="utf-8") as f:
                current = json.load(f)
        except Exception:
            current = {}

    if payload.provider:
        prov = payload.provider.lower()
        settings.llm_provider = prov
        current["llm_provider"] = prov
    if payload.api_key is not None:
        if payload.provider == "anthropic":
            settings.anthropic_api_key = payload.api_key
            current["anthropic_api_key"] = payload.api_key
        elif payload.provider == "gemini":
            settings.gemini_api_key = payload.api_key
            current["gemini_api_key"] = payload.api_key
        else:
            settings.openai_api_key = payload.api_key
            current["openai_api_key"] = payload.api_key
    if payload.model:
        settings.openai_model = payload.model
        current["openai_model"] = payload.model
    if payload.base_url:
        settings.openai_base_url = payload.base_url
        current["openai_base_url"] = payload.base_url

    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(current, f, indent=2)

    has_key = bool(
        settings.openai_api_key or settings.anthropic_api_key or settings.gemini_api_key
    )
    return {
        "status": "updated",
        "provider": settings.llm_provider,
        "model": settings.openai_model,
        "has_key": has_key,
    }


@app.get("/interview/problems")
async def list_problems():
    """List available system design interview problems with metadata."""
    problem_ids = ProblemLoader.list_problems()
    details = []
    for pid in problem_ids:
        try:
            pdata = ProblemLoader.load_problem(pid)
            details.append({
                "id": pid,
                "title": pdata.get("title", pid),
                "belt": pdata.get("belt", "white"),
                "difficulty": pdata.get("difficulty", "medium"),
                "prompt": pdata.get("prompt", ""),
            })
        except Exception:
            details.append({"id": pid, "title": pid, "belt": "white"})
    return {"problems": problem_ids, "details": details}


@app.post("/interview/start", response_model=StartInterviewResponse)
async def start_interview(payload: StartInterviewRequest):
    """Initializes a new interview session and checkpoints the opening state."""
    problem_id = payload.problem
    try:
        problem_data = ProblemLoader.load_problem(problem_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    session_id = str(uuid.uuid4())

    # Opening statement from Requirements Analyst
    opening_q = problem_data.get("prompt", "Design a scalable system for this problem.")
    prob_title = problem_data.get("title", problem_id)
    opening_msg = (
        f"🥋 Welcome to the Dojo. Today's challenge: **{prob_title}**.\n\n"
        f"**Prompt:** {opening_q}\n\n"
        f"The Requirements Analyst bows: Before sketching architecture, what are the core "
        f"functional requirements and expected scale (DAU, write/read QPS) you anticipate?"
    )

    # Seed initial InterviewState
    from app.models.state import ChatMessage

    initial_state = InterviewState(
        problem=problem_id,
        stage="CLARIFYING",
        turnCount=1,
        lastSpeaker="analyst",
        speakingTurns={
            "moderator": 0,
            "analyst": 1,
            "architect": 0,
            "skeptic": 0,
            "hiring_manager": 0,
        },
        messages=[
            ChatMessage(
                role="assistant",
                sender="analyst",
                content=opening_msg,
            )
        ],
    )

    # Save initial checkpoint
    checkpointer.save_state(session_id, initial_state)

    return StartInterviewResponse(
        session_id=session_id,
        message=opening_msg,
        state=initial_state,
    )


@app.post("/interview/turn", response_model=TurnResponse)
async def submit_turn(payload: TurnRequest):
    """Processes a user turn, updates InterviewState, and saves the new checkpoint."""
    current_state = checkpointer.get_latest_state(payload.session_id)
    if not current_state:
        raise HTTPException(
            status_code=404,
            detail=f"Interview session '{payload.session_id}' not found.",
        )

    speaker, response_text, updated_state = process_turn(
        state=current_state,
        user_message=payload.user_message,
        whiteboard=payload.whiteboard,
        session_id=payload.session_id,
    )

    # Persist the updated state to SQLite
    checkpointer.save_state(payload.session_id, updated_state)

    return TurnResponse(
        session_id=payload.session_id,
        speaker=speaker,
        response=response_text,
        state=updated_state,
    )


@app.get("/interview/{session_id}")
async def get_interview_state(session_id: str):
    """Retrieves the latest checkpoint for session resumption."""
    current_state = checkpointer.get_latest_state(session_id)
    if not current_state:
        raise HTTPException(
            status_code=404,
            detail=f"Interview session '{session_id}' not found.",
        )
    return {
        "session_id": session_id,
        "state": current_state,
        "checkpoints": checkpointer.list_checkpoints(session_id),
    }


# =========================================================================
# Local Observability & Tracing Endpoints
# =========================================================================


@app.get("/api/traces")
async def list_traces(
    session_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    """Lists local execution traces for debugging and performance inspection."""
    from app.observability.store import trace_store

    traces = trace_store.list_traces(
        session_id=session_id,
        status=status,
        limit=limit,
        offset=offset,
    )
    return {"traces": traces, "count": len(traces)}


@app.get("/api/traces/stats")
async def get_trace_stats():
    """Returns aggregated latency, token usage, and error statistics."""
    from app.observability.store import trace_store

    return trace_store.get_stats()


@app.get("/api/traces/{trace_id}")
async def get_trace(trace_id: str):
    """Retrieves full trace details with hierarchical spans and attributes."""
    from app.observability.store import trace_store

    trace = trace_store.get_trace(trace_id)
    if not trace:
        raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found.")
    return trace.model_dump()


@app.delete("/api/traces")
async def clear_traces(session_id: str | None = None):
    """Clears local traces from SQLite."""
    from app.observability.store import trace_store

    deleted = trace_store.clear_traces(session_id=session_id)
    return {"status": "cleared", "deleted_count": deleted}


# Mount static files for packaged web client if available
static_dir = Path(__file__).resolve().parent / "static"
if static_dir.exists() and static_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
else:

    @app.get("/")
    async def root():
        return {
            "service": "DesignDojo API",
            "status": "online",
            "version": "0.2.0",
            "stage": "Week 1 - Day 4 requirements & LLM Sparring",
        }

