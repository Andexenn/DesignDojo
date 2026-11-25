"""API endpoints for interview sparring lifecycle and session resumption."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from designdojo.core.dependencies import get_interview_service
from designdojo.models.state import (
    StartInterviewRequest,
    StartInterviewResponse,
    TurnRequest,
    TurnResponse,
)
from designdojo.schemas.observability import InterviewSessionResponse
from designdojo.services.interview_service import InterviewService

router = APIRouter(prefix="/interview", tags=["Interview"])


@router.post("/start", response_model=StartInterviewResponse)
async def start_interview(
    payload: StartInterviewRequest,
    service: InterviewService = Depends(get_interview_service),
) -> StartInterviewResponse:
    """Initializes a new interview session and checkpoints the opening state."""
    return service.start_interview(payload.problem, target_belt=payload.target_belt)


@router.post("/turn", response_model=TurnResponse)
async def submit_turn(
    payload: TurnRequest,
    service: InterviewService = Depends(get_interview_service),
) -> TurnResponse:
    """Processes a user turn, updates InterviewState, and saves the new checkpoint."""
    return service.submit_turn(payload)


@router.get("/{session_id}", response_model=InterviewSessionResponse)
async def get_interview_state(
    session_id: str,
    service: InterviewService = Depends(get_interview_service),
) -> InterviewSessionResponse:
    """Retrieves the latest checkpoint for session resumption."""
    return service.get_interview_session(session_id)
