"""Service managing interview session lifecycle, checkpointer, and LangGraph turn processing."""

from __future__ import annotations

import uuid

from fastapi import HTTPException

from designdojo.graph.builder import process_turn
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import (
    ChatMessage,
    InterviewState,
    StartInterviewResponse,
    TurnRequest,
    TurnResponse,
)
from designdojo.schemas.observability import InterviewSessionResponse


class InterviewService:
    """Orchestrates interview sessions, checkpointer persistence, and LangGraph execution."""

    def __init__(self, checkpointer: InterviewCheckpointer) -> None:
        self.checkpointer = checkpointer

    def start_interview(self, problem_id: str) -> StartInterviewResponse:
        """Initializes a new interview session and checkpoints the opening state."""
        try:
            problem_data = ProblemLoader.load_problem(problem_id)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

        session_id = str(uuid.uuid4())
        opening_q = problem_data.get("prompt", "Design a scalable system for this problem.")
        prob_title = problem_data.get("title", problem_id)
        opening_msg = (
            f"🥋 Welcome to the Dojo. Today's challenge: **{prob_title}**.\n\n"
            f"**Prompt:** {opening_q}\n\n"
            f"The Requirements Analyst bows: Take it from here. "
            f"What clarifying questions do you have about the scope, scale, or constraints "
            f"before we consider architecture?"
        )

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

        self.checkpointer.save_state(session_id, initial_state)

        return StartInterviewResponse(
            session_id=session_id,
            message=opening_msg,
            state=initial_state,
        )

    def submit_turn(self, payload: TurnRequest) -> TurnResponse:
        """Processes an interview turn through LangGraph and persists the new checkpoint."""
        current_state = self.checkpointer.get_latest_state(payload.session_id)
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

        self.checkpointer.save_state(payload.session_id, updated_state)

        return TurnResponse(
            session_id=payload.session_id,
            speaker=speaker,
            response=response_text,
            state=updated_state,
        )

    def get_interview_session(self, session_id: str) -> InterviewSessionResponse:
        """Retrieves session state and history checkpoints for resumption."""
        current_state = self.checkpointer.get_latest_state(session_id)
        if not current_state:
            raise HTTPException(
                status_code=404,
                detail=f"Interview session '{session_id}' not found.",
            )

        checkpoints = self.checkpointer.list_checkpoints(session_id)
        return InterviewSessionResponse(
            session_id=session_id,
            state=current_state,
            checkpoints=checkpoints,
        )
