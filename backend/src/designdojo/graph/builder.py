from __future__ import annotations

from typing import Any

from designdojo.config import settings
from designdojo.core.sanitizer import sanitize_str
from designdojo.graph.workflow import InterviewGraphState, interview_workflow
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import AgentId, ChatMessage, InterviewState
from designdojo.observability.tracer import trace_turn


def process_turn(
    state: InterviewState,
    user_message: str,
    whiteboard: str | None = None,
    session_id: str | None = None,
) -> tuple[AgentId, str, InterviewState]:
    """Processes an interview turn using the compiled LangGraph Supervisor workflow.

    Executes silent pre-turn workers (Extractor, GraphBuilder, FactChecker),
    runs the Moderator Supervisor with gate/balance tools, conditionally routes
    to the active specialist speaker node, and executes post-turn workers
    (CoverageTracker, EvidenceRecorder) while recording local traces.
    """
    user_message = sanitize_str(user_message)
    input_truncated = False
    max_msg_chars = max(200, int(settings.max_user_message_chars))
    if len(user_message) > max_msg_chars:
        user_message = user_message[:max_msg_chars].rstrip()
        input_truncated = True

    updated_state = state.model_copy(deep=True)
    updated_state.turnCount += 1

    if whiteboard is not None:
        max_wb_chars = max(500, int(settings.max_whiteboard_chars))
        clean_wb = sanitize_str(whiteboard)
        updated_state.whiteboard = (
            clean_wb[:max_wb_chars] if len(clean_wb) > max_wb_chars else clean_wb
        )

    # Append candidate user message to conversation transcript
    updated_state.messages.append(
        ChatMessage(
            role="user",
            sender="candidate",
            content=user_message,
        )
    )

    # Load problem canon
    problem_data: dict[str, Any] = ProblemLoader.load_problem(updated_state.problem)

    with trace_turn(
        session_id=session_id or "local-session",
        turn_number=updated_state.turnCount,
        stage=updated_state.stage,
        problem_id=updated_state.problem,
        user_message=user_message,
    ) as trace:
        # 1. Moderator supervisor decision & graph workflow
        with trace.span("moderator.decide") as span:
            graph_input = InterviewGraphState(
                state=updated_state,
                user_message=user_message,
                problem_data=problem_data,
            )
            result = interview_workflow.invoke(graph_input)

            if isinstance(result, dict):
                final_state: InterviewState = result["state"]
                speaker: AgentId = result.get("active_speaker", "analyst")
                response_text: str = result.get("response_text", "")
                meta: dict[str, Any] = result.get("meta", {})
            else:
                final_state = result.state
                speaker = result.active_speaker
                response_text = result.response_text
                meta = result.meta

            span.set_attributes(
                speaker=speaker,
                tool_calls_count=len(final_state.toolCalls),
                coverage_count=len(final_state.coverage),
                stage=final_state.stage,
                input_truncated=input_truncated,
                skill_arbitration=meta.get("skill_arbitration"),
            )

        # 2. Specialist execution span
        with trace.span(f"{speaker}.process") as span:
            span.set_attributes(
                response_length=len(response_text),
                tools_used=[t.tool for t in final_state.toolCalls],
                components_count=len(final_state.componentsMentioned),
            )

        # Record summary metrics
        usage = meta.get("usage", {})
        trace.set_summary(
            active_speaker=speaker,
            model=meta.get("model", ""),
            provider=meta.get("provider", ""),
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            response_preview=response_text,
        )

        return speaker, response_text, final_state
