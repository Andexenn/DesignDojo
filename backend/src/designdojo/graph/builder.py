from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from designdojo.config import settings
from designdojo.constants.guardrails import (
    contains_non_english_input,
    is_fast_prompt_injection,
)
from designdojo.core.sanitizer import sanitize_str
from designdojo.graph.suggestions import suggest_replies
from designdojo.graph.workers import translator_worker
from designdojo.graph.workflow import InterviewGraphState, interview_workflow
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import (
    AgentId,
    ChatMessage,
    ImageAttachment,
    ImageAttachmentRef,
    InterviewState,
    TurnAction,
)
from designdojo.observability.tracer import trace_turn


def process_turn(
    state: InterviewState,
    user_message: str = "",
    whiteboard: str | None = None,
    session_id: str | None = None,
    action: TurnAction = "chat",
    attachments: list[ImageAttachment] | None = None,
    progress: Callable[..., None] | None = None,
) -> tuple[AgentId, str, InterviewState]:
    """Processes an interview turn using the compiled LangGraph Supervisor workflow.

    Executes silent pre-turn workers (Extractor, GraphBuilder, FactChecker),
    runs the Moderator Supervisor with gate/balance tools, conditionally routes
    to the active specialist speaker node, and executes post-turn workers
    (CoverageTracker, EvidenceRecorder) while recording local traces.
    """
    user_message = sanitize_str(user_message)
    turn_t0 = time.perf_counter()
    input_truncated = False
    max_msg_chars = max(200, int(settings.max_user_message_chars))
    if len(user_message) > max_msg_chars:
        user_message = user_message[:max_msg_chars].rstrip()
        input_truncated = True

    updated_state = state.model_copy(deep=True)
    updated_state.turnCount += 1

    # Session turn & token ceiling check (EC-019): degrade cleanly before calling live LLMs
    if (
        updated_state.sessionTokensUsed >= max(1000, int(settings.max_session_tokens))
        or updated_state.turnCount > max(10, int(settings.max_session_turns))
    ):
        updated_state.budgetDegraded = True

    if whiteboard is not None:
        max_wb_chars = max(500, int(settings.max_whiteboard_chars))
        clean_wb = sanitize_str(whiteboard)
        updated_state.whiteboard = (
            clean_wb[:max_wb_chars] if len(clean_wb) > max_wb_chars else clean_wb
        )

    # Screen raw chat/whiteboard channels before translation so cross-lingual attacks skip Slot 3
    raw_injection_detected = is_fast_prompt_injection(user_message) or (
        bool(updated_state.whiteboard) and is_fast_prompt_injection(updated_state.whiteboard)
    )

    # Translate non-English input to technical English before routing/extraction (EC-017)
    non_english_detected = contains_non_english_input(user_message)
    raw_original_message: str | None = None
    input_translated = False
    translation_usage: dict[str, int] = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }
    effective_message = user_message
    if non_english_detected and not raw_injection_detected:
        translated_text, input_translated, translation_usage = (
            translator_worker.translate_to_english(
                user_message,
                budget_degraded=updated_state.budgetDegraded,
            )
        )
        if input_translated:
            raw_original_message = user_message
            effective_message = translated_text

    # Append candidate user message to conversation transcript (English text + optional raw copy)
    updated_state.messages.append(
        ChatMessage(
            role="user",
            sender="candidate",
            content=effective_message,
            original_content=raw_original_message,
            attachments=[
                ImageAttachmentRef(
                    name=item.name,
                    media_type=item.media_type,
                    attachment_id=item.attachment_id,
                    object_key=item.object_key,
                    size_bytes=item.size_bytes,
                )
                for item in (attachments or [])
            ],
        )
    )
    pre_turn_msg_count = len(updated_state.messages)

    # Load problem canon
    problem_data: dict[str, Any] = ProblemLoader.load_problem(updated_state.problem)

    with trace_turn(
        session_id=session_id or "local-session",
        turn_number=updated_state.turnCount,
        stage=updated_state.stage,
        problem_id=updated_state.problem,
        user_message=effective_message,
        demo_session=updated_state.demo_stage is not None,
    ) as trace:
        # 1. Moderator supervisor decision & graph workflow
        with trace.span("turn") as span:
            graph_input = InterviewGraphState(
                state=updated_state,
                user_message=effective_message,
                action=action,
                problem_data=problem_data,
                meta={
                    "non_english_detected": non_english_detected,
                    "input_translated": input_translated,
                    "raw_user_message": user_message,
                    "action": action,
                    "progress": progress,
                },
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

            jev_meta = meta.get("jev") or {}
            guard_meta = meta.get("output_guard")
            if isinstance(guard_meta, dict):
                final_state.route = {**(final_state.route or {}), "output_guard": guard_meta}

            llm_error = meta.get("llm_error")
            if isinstance(llm_error, dict):
                final_state.route = {**(final_state.route or {}), "llm_error": llm_error}

            # Scrub hostile prompt-injection text from persisted whiteboard state (MQ-001)
            if meta.get("turn_analysis_intent") == "prompt_injection" and whiteboard is not None:
                final_state.whiteboard = state.whiteboard

            span.set_attributes(
                speaker=speaker,
                action=action,
                tool_calls_count=len(final_state.toolCalls),
                coverage_count=len(final_state.coverage),
                stage=final_state.stage,
                input_truncated=input_truncated,
                skill_arbitration=meta.get("skill_arbitration"),
                budget_degraded=final_state.budgetDegraded,
                non_english_detected=non_english_detected,
                input_translated=input_translated,
                analyzer_model=meta.get("analyzer_model", ""),
                turn_analysis_intent=meta.get("turn_analysis_intent", "normal"),
                turn_analysis_usage=meta.get("turn_analysis_usage", {}),
                timings_ms=meta.get("timings_ms", {}),
                jev_mode=jev_meta.get("mode", "off"),
                jev_invoked=bool(jev_meta.get("invoked", False)),
                jev_latency_ms=jev_meta.get("latency_ms", 0.0),
                jev_applied=jev_meta.get("applied_changes", []),
                output_guard_passed=bool((guard_meta or {}).get("passed", True)),
                output_guard_repaired=bool((guard_meta or {}).get("repaired", False)),
                output_guard_retries=int((guard_meta or {}).get("retries_used", 0)),
                output_guard_violations=list((guard_meta or {}).get("violations", [])),
                output_guard_initial_violations=list(
                    (guard_meta or {}).get("initial_violations", [])
                ),
                llm_error=llm_error,
            )

            # Real per-stage spans from the pipeline's own measurements. `turn` is
            # the only span that covers the whole turn; these children break it down
            # so the analyzer/speaker time never hides inside routing.
            timings = meta.get("timings_ms", {}) or {}
            turn_span_id = span.span.span_id

            def _stage_ms(key: str) -> float:
                try:
                    return max(0.0, float(timings.get(key, 0.0) or 0.0))
                except (TypeError, ValueError):
                    return 0.0

            stage_spans = [
                (
                    "turn_analyzer",
                    "turn_analyzer_ms",
                    {
                        "model": meta.get("analyzer_model", ""),
                        "intent": meta.get("turn_analysis_intent", "normal"),
                        "usage": meta.get("turn_analysis_usage", {}),
                    },
                ),
                (
                    "openjev.decide",
                    "openjev_ms",
                    {
                        "mode": jev_meta.get("mode", "off"),
                        "invoked": bool(jev_meta.get("invoked", False)),
                        "latency_ms": jev_meta.get("latency_ms", 0.0),
                        "applied": jev_meta.get("applied_changes", []),
                    },
                ),
                (
                    "moderator.route",
                    "moderator_ms",
                    {
                        "speaker": speaker,
                        "action": action,
                        "stage": final_state.stage,
                        "tool_calls_count": len(final_state.toolCalls),
                        "coverage_count": len(final_state.coverage),
                        "skill_arbitration": meta.get("skill_arbitration"),
                    },
                ),
                (
                    f"{speaker}.render",
                    "speaker_ms",
                    {
                        "model": meta.get("model", ""),
                        "provider": meta.get("provider", ""),
                        "usage": meta.get("usage", {}),
                        "response_length": len(response_text),
                        "output_guard": guard_meta or {},
                        "llm_error": llm_error,
                    },
                ),
            ]
            offset_ms = 0.0
            for stage_name, timing_key, stage_attrs in stage_spans:
                duration_ms = _stage_ms(timing_key)
                trace.record_span(
                    stage_name,
                    parent_span_id=turn_span_id,
                    start_offset_ms=offset_ms,
                    duration_ms=duration_ms,
                    attributes=stage_attrs,
                    base_iso=span.span.start_time,
                )
                offset_ms += duration_ms

            overhead_ms = max(0.0, trace.elapsed_ms() - offset_ms)
            if overhead_ms > 1.0:
                trace.record_span(
                    "turn.overhead",
                    parent_span_id=turn_span_id,
                    start_offset_ms=offset_ms,
                    duration_ms=overhead_ms,
                    attributes={"stage": final_state.stage},
                    base_iso=span.span.start_time,
                )

        # Record summary metrics & accumulate session token budget (EC-019)
        usage = meta.get("usage", {})
        analysis_usage = meta.get("turn_analysis_usage", {})
        mod_meta = meta.get("moderator_meta")
        mod_usage = (
            mod_meta.get("usage", {})
            if isinstance(mod_meta, dict) and speaker != "moderator"
            else {}
        )
        prompt_tokens = (
            int(usage.get("prompt_tokens", 0))
            + int(analysis_usage.get("prompt_tokens", 0))
            + int(mod_usage.get("prompt_tokens", 0))
            + translation_usage["prompt_tokens"]
        )
        completion_tokens = (
            int(usage.get("completion_tokens", 0))
            + int(analysis_usage.get("completion_tokens", 0))
            + int(mod_usage.get("completion_tokens", 0))
            + translation_usage["completion_tokens"]
        )
        turn_total_tokens = (
            int(
                usage.get("total_tokens")
                or (int(usage.get("prompt_tokens", 0)) + int(usage.get("completion_tokens", 0)))
            )
            + int(
                analysis_usage.get("total_tokens")
                or (
                    int(analysis_usage.get("prompt_tokens", 0))
                    + int(analysis_usage.get("completion_tokens", 0))
                )
            )
            + int(
                mod_usage.get("total_tokens")
                or (
                    int(mod_usage.get("prompt_tokens", 0))
                    + int(mod_usage.get("completion_tokens", 0))
                )
            )
            + translation_usage["total_tokens"]
        )
        max_session_tokens = max(1000, int(settings.max_session_tokens))
        final_state.sessionTokensUsed += turn_total_tokens
        if final_state.sessionTokensUsed >= max_session_tokens:
            final_state.budgetDegraded = True

        turn_duration_ms = round((time.perf_counter() - turn_t0) * 1000.0, 1)
        llm_tps = float(meta.get("llm_tokens_per_sec", 0.0) or 0.0)
        if llm_tps <= 0.0 and isinstance(mod_meta, dict):
            llm_tps = float(mod_meta.get("llm_tokens_per_sec", 0.0) or 0.0)
        llm_latency_ms = float(meta.get("llm_latency_ms", 0.0) or 0.0)
        speaker_completion_tokens = int(usage.get("completion_tokens", 0) or 0)
        if llm_tps > 0.0:
            tokens_per_sec = round(llm_tps, 1)
        elif speaker_completion_tokens > 0 and llm_latency_ms > 0.0:
            tokens_per_sec = round(speaker_completion_tokens / (llm_latency_ms / 1000.0), 1)
        elif completion_tokens > 0 and turn_duration_ms > 0.0:
            tokens_per_sec = round(completion_tokens / (turn_duration_ms / 1000.0), 1)
        else:
            tokens_per_sec = 0.0

        # Active single-call prompt window (never double-counted across OutputGuard retries)
        context_tokens = (
            int(meta.get("context_prompt_tokens", 0) or 0)
            or int(usage.get("prompt_tokens", 0) or 0)
            or int(analysis_usage.get("prompt_tokens", 0) or 0)
        )
        context_estimated = False
        if context_tokens <= 0:
            compacted_idx = int(final_state.memory.compacted_up_to_index)
            active_chars = sum(
                len(m.content or "") for m in final_state.messages[compacted_idx:]
            )
            active_chars += len(final_state.memory.summary or "")
            active_chars += len(final_state.whiteboard or "")
            context_tokens = max(1, round(active_chars / 4)) if active_chars > 0 else 0
            context_estimated = context_tokens > 0

        new_assistant_msgs = [
            {"sender": m.sender, "content": m.content}
            for m in final_state.messages[pre_turn_msg_count:]
            if m.role == "assistant" and m.content.strip()
        ]
        if not new_assistant_msgs and response_text.strip():
            new_assistant_msgs = [{"sender": speaker, "content": response_text}]

        final_state.route = {
            **(final_state.route or {}),
            "turn_messages": new_assistant_msgs,
            "suggested_replies": suggest_replies(final_state, response_text),
            "turn_metrics": {
                "duration_ms": turn_duration_ms,
                "llm_latency_ms": round(llm_latency_ms, 1),
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": turn_total_tokens,
                "context_tokens": context_tokens,
                "context_estimated": context_estimated,
                "tokens_per_sec": tokens_per_sec,
                "session_tokens_used": final_state.sessionTokensUsed,
                "max_session_tokens": max_session_tokens,
                "context_messages": max(
                    0, len(final_state.messages) - int(final_state.memory.compacted_up_to_index)
                ),
                "total_messages": len(final_state.messages),
                "compaction_count": int(final_state.memory.compaction_count),
                "model": str(meta.get("model") or ""),
                "jev_invoked": bool(jev_meta.get("invoked", False)),
                "jev_latency_ms": float(jev_meta.get("latency_ms", 0.0) or 0.0),
            },
        }

        trace.set_summary(
            active_speaker=speaker,
            model=meta.get("model", ""),
            provider=meta.get("provider", ""),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            response_preview=response_text,
        )

        return speaker, response_text, final_state
