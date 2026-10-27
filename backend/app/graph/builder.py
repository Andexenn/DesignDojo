from __future__ import annotations

from typing import Any

from app.graph.moderator import moderator
from app.loaders.problem_loader import ProblemLoader
from app.models.state import AgentId, InterviewState


def process_turn(
    state: InterviewState,
    user_message: str,
    whiteboard: str | None = None,
) -> tuple[AgentId, str, InterviewState]:
    """Processes a single interview turn using the Moderator Supervisor node.

    Evaluates stage gates, panel balance, and routes to the appropriate specialist.
    """
    updated_state = state.model_copy(deep=True)
    updated_state.turnCount += 1

    if whiteboard is not None:
        updated_state.whiteboard = whiteboard

    # Load problem canon
    problem_data: dict[str, Any] = ProblemLoader.load_problem(updated_state.problem)

    # Extract any common keywords for components mentioned
    lower_msg = user_message.lower()
    for keyword in ["Redis", "Postgres", "MySQL", "Kafka", "DynamoDB", "S3", "Cassandra", "Nginx"]:
        if keyword.lower() in lower_msg and keyword not in updated_state.componentsMentioned:
            updated_state.componentsMentioned.append(keyword)

    # 1. Moderator supervisor decision
    decision = moderator.decide(updated_state, user_message, problem_data)

    # 2. Apply stage transition if decided
    if decision.advance_stage and decision.new_stage:
        updated_state.stage = decision.new_stage

    next_speaker = decision.next_speaker

    # 3. Update speaking turns
    updated_state.speakingTurns[next_speaker] = updated_state.speakingTurns.get(next_speaker, 0) + 1
    updated_state.lastSpeaker = next_speaker

    # 4. Generate response content
    if decision.transition_message:
        response_text = decision.transition_message
    elif next_speaker == "analyst":
        q_bank = problem_data.get("question_bank", {}).get("requirements_analyst", [])
        fallback_q = (
            "Before discussing components, what write volume and latency "
            "constraints do you anticipate?"
        )
        response_text = q_bank[0] if q_bank else fallback_q
    elif next_speaker == "architect":
        q_bank = problem_data.get("question_bank", {}).get("data_architect", [])
        fallback_q = (
            "Walk me through the data model. What is the primary key and partitioning strategy?"
        )
        response_text = q_bank[0] if q_bank else fallback_q
    elif next_speaker == "skeptic":
        q_bank = problem_data.get("question_bank", {}).get("scalability_skeptic", [])
        fallback_q = "What happens at 100x traffic? What breaks first: the database or the cache?"
        response_text = q_bank[0] if q_bank else fallback_q
    elif next_speaker == "hiring_manager":
        response_text = (
            "[Hiring Manager] That's time. I'm compiling your scorecard across requirements, "
            "data modeling, scalability reasoning, and trade-off articulation."
        )
    else:
        response_text = (
            f"[{next_speaker.replace('_', ' ').title()}] Acknowledged. Defend your trade-offs."
        )

    return next_speaker, response_text, updated_state
