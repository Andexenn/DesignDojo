from __future__ import annotations

from typing import Any

from app.loaders.problem_loader import ProblemLoader
from app.models.state import AgentId, InterviewState


def process_turn(
    state: InterviewState,
    user_message: str,
    whiteboard: str | None = None,
) -> tuple[AgentId, str, InterviewState]:
    """Processes a single interview turn, updating InterviewState.

    Prepares for Day 3 (Moderator Supervisor LLM) and Day 4 (Requirements Analyst LLM).
    """
    updated_state = state.model_copy(deep=True)
    updated_state.turnCount += 1

    if whiteboard is not None:
        updated_state.whiteboard = whiteboard

    # Load problem canon
    problem_data: dict[str, Any] = ProblemLoader.load_problem(updated_state.problem)

    # Simple mention routing override check (@data, @skeptic, @hm)
    lower_msg = user_message.lower()
    next_speaker: AgentId = "analyst"

    if "@data" in lower_msg or "@architect" in lower_msg:
        next_speaker = "architect"
    elif "@skeptic" in lower_msg:
        next_speaker = "skeptic"
    elif "@hm" in lower_msg or "@hiring" in lower_msg:
        next_speaker = "hiring_manager"
    else:
        # Default stage-based routing
        if updated_state.stage == "CLARIFYING":
            next_speaker = "analyst"
        elif updated_state.stage == "HIGH_LEVEL":
            next_speaker = "moderator"
        elif updated_state.stage == "DEEP_DIVE":
            next_speaker = "architect"
        elif updated_state.stage == "WRAP_UP":
            next_speaker = "hiring_manager"

    # Update speaking turns
    updated_state.speakingTurns[next_speaker] = (
        updated_state.speakingTurns.get(next_speaker, 0) + 1
    )
    updated_state.lastSpeaker = next_speaker

    # Extract any common keywords for components mentioned
    for keyword in ["Redis", "Postgres", "MySQL", "Kafka", "DynamoDB", "S3", "Cassandra", "Nginx"]:
        if keyword.lower() in lower_msg and keyword not in updated_state.componentsMentioned:
            updated_state.componentsMentioned.append(keyword)

    # Initial response logic for Day 2 walking skeleton
    if next_speaker == "analyst":
        q_bank = problem_data.get("question_bank", {}).get("requirements_analyst", [])
        fallback_q = (
            "Before discussing components, what write volume and latency "
            "constraints do you anticipate?"
        )
        response_text = q_bank[0] if q_bank else fallback_q
    else:
        response_text = (
            f"[{next_speaker.replace('_', ' ').title()}] Acknowledged. Defend your trade-offs."
        )

    return next_speaker, response_text, updated_state
