from __future__ import annotations

import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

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


@app.get("/")
async def root():
    return {
        "service": "DesignDojo API",
        "status": "online",
        "version": "0.2.0",
        "stage": "Week 1 - Day 2 Core API & State Machine",
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/interview/problems")
async def list_problems():
    """List available system design interview problems."""
    return {"problems": ProblemLoader.list_problems()}


@app.post("/interview/start", response_model=StartInterviewResponse)
async def start_interview(payload: StartInterviewRequest):
    """Initializes a new interview session and checkpoints the opening state."""
    problem_id = payload.problem
    try:
        problem_data = ProblemLoader.load_problem(problem_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    session_id = str(uuid.uuid4())

    # Seed initial InterviewState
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
    )

    # Save initial checkpoint
    checkpointer.save_state(session_id, initial_state)

    # Opening statement from Requirements Analyst
    opening_q = problem_data.get("prompt", "Design a scalable system for this problem.")
    prob_title = problem_data.get("title", problem_id)
    opening_msg = (
        f"🥋 Welcome to the Dojo. Today's challenge: **{prob_title}**.\n\n"
        f"**Prompt:** {opening_q}\n\n"
        f"[Requirements Analyst]: Before sketching architecture, what are the core functional "
        f"requirements and expected scale (DAU, write/read QPS) you anticipate?"
    )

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
