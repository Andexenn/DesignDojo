"""Memory management worker: refetchable tool-output clearing & rolling compaction.

Preserves `InterviewState.messages` as an append-only verbatim ledger (required by
HIR-002 `verify_quote` and `probe_stability`) while keeping LLM prompt context and
tool payloads compact across long multi-turn interviews.
"""

from __future__ import annotations

import logging
from typing import Any

from designdojo.config import settings
from designdojo.models.state import ChatMessage, InterviewState, ToolExecutionRecord

logger = logging.getLogger("designdojo.memory")

# Pure, deterministic tools whose outputs can be cleared and recomputed on demand.
REFETCHABLE_TOOLS: frozenset[str] = frozenset(
    {
        "stage_gate_status",
        "estimate_qps",
        "get_canon_pitfalls",
        "simulate_load",
        "get_consistency_reference",
        "get_scale_facts",
        "get_failure_catalog",
    }
)

# Ledger / state-transition records whose outputs must stay intact.
NON_REFETCHABLE_TOOLS: frozenset[str] = frozenset(
    {
        "advance_stage",
        "calculate_score",
    }
)


def is_tool_refetchable(record: ToolExecutionRecord) -> bool:
    """Returns True if a tool call's output can be safely cleared and recomputed later."""
    if record.tool in NON_REFETCHABLE_TOOLS:
        return False
    if record.tool in REFETCHABLE_TOOLS:
        return True
    return bool(record.refetchable)


def refetch_tool_call(record: ToolExecutionRecord, state: InterviewState) -> Any:
    """Re-executes a cleared refetchable tool call from its stored arguments."""
    if not is_tool_refetchable(record):
        return record.result

    args = record.args or {}
    if record.tool == "stage_gate_status":
        from designdojo.tools.moderator_tools import stage_gate_status

        return stage_gate_status(state)

    if record.tool == "estimate_qps":
        from designdojo.tools.analyst_tools import estimate_qps

        return estimate_qps(
            volume=int(args.get("volume", 100_000_000)),
            period=str(args.get("period", "month")),
        )

    if record.tool == "get_canon_pitfalls":
        from designdojo.tools.architect_tools import get_canon_pitfalls

        return get_canon_pitfalls(str(args.get("problem", state.problem)))

    if record.tool == "get_consistency_reference":
        from designdojo.tools.architect_tools import get_consistency_reference

        return get_consistency_reference(str(args.get("technology", "")))

    if record.tool == "simulate_load":
        from designdojo.tools.skeptic_tools import simulate_load

        return simulate_load(
            base_qps=float(args.get("base_qps", 400.0)),
            multiplier=float(args.get("multiplier", 100.0)),
        )

    return record.result


def _format_args_preview(args: dict[str, Any]) -> str:
    if not args:
        return ""
    parts = [f"{k}={v!r}" for k, v in list(args.items())[:4]]
    return ", ".join(parts)


class MemoryCompactorWorker:
    """Silent post-turn memory manager performing two-stage context compaction:

    1. Tool-output clearing: replaces stale refetchable tool outputs with compact
       recompute stubs while preserving args and non-refetchable ledger records.
    2. Rolling conversation compaction: summarizes older messages into
       `state.memory.summary` without deleting verbatim `state.messages`.
    """

    def clear_stale_tool_outputs(
        self,
        state: InterviewState,
        keep_recent_tools: int | None = None,
        min_turn_age: int | None = None,
        force: bool = False,
    ) -> int:
        """Clears stale refetchable tool outputs outside the active recency window."""
        keep_n = (
            settings.memory_keep_recent_tools
            if keep_recent_tools is None
            else max(0, keep_recent_tools)
        )
        age_cutoff = (
            settings.memory_tool_clear_min_turn_age
            if min_turn_age is None
            else max(0, min_turn_age)
        )

        total_tools = len(state.toolCalls)
        protected_start = max(0, total_tools - keep_n)
        cleared_now = 0

        for idx, rec in enumerate(state.toolCalls):
            if idx >= protected_start and not force:
                continue
            if rec.cleared or rec.result is None:
                continue
            if not is_tool_refetchable(rec):
                continue

            # Respect turn-age threshold unless force=True
            if not force and rec.turn > 0 and (state.turnCount - rec.turn) < age_cutoff:
                continue

            args_str = _format_args_preview(rec.args)
            rec.result = f"[cleared: refetchable — re-run {rec.tool}({args_str}) if needed]"
            rec.cleared = True
            cleared_now += 1

        if cleared_now > 0:
            state.memory.cleared_tool_outputs += cleared_now

        return cleared_now

    def _summarize_deterministic(
        self,
        state: InterviewState,
        span: list[ChatMessage],
        prior_summary: str,
        max_chars: int,
    ) -> str:
        """Zero-hallucination deterministic compaction grounded strictly in state & span."""
        lines: list[str] = []

        if prior_summary:
            # Keep prior structured highlights concisely when rolling forward
            prior_lines = [
                ln.strip()
                for ln in prior_summary.splitlines()
                if ln.strip() and not ln.strip().startswith("- Stage:")
            ]
            if prior_lines:
                lines.append("Earlier highlights: " + " | ".join(prior_lines[:3])[:360])

        lines.append(
            f"- Stage: {state.stage} | Problem: {state.problem} "
            f"(target belt: {state.target_belt or 'default'})"
        )
        if state.requirements.scaleEstimates:
            lines.append("- Scale banked: " + "; ".join(state.requirements.scaleEstimates[:6]))
        if state.requirements.functional:
            lines.append("- Functional banked: " + "; ".join(state.requirements.functional[:6]))
        if state.requirements.nonFunctional:
            lines.append(
                "- Non-functional banked: " + "; ".join(state.requirements.nonFunctional[:6])
            )
        if state.componentsMentioned:
            lines.append("- Components discussed: " + ", ".join(state.componentsMentioned[:10]))
        if state.unresolvedQuestions:
            lines.append("- Open issues: " + "; ".join(state.unresolvedQuestions[:3]))
        if state.activeScenario:
            lines.append(f"- Active drill: {state.activeScenario}")

        # Capture concise verbatim excerpts of candidate turns in the compacted span
        cand_points: list[str] = []
        for msg in span:
            if msg.role == "user" or msg.sender == "candidate":
                snippet = " ".join(msg.content.split())
                if snippet:
                    cand_points.append(snippet[:140])
        if cand_points:
            lines.append("- Compacted candidate points: " + " || ".join(cand_points[-4:]))

        summary = "\n".join(lines).strip()
        if len(summary) > max_chars:
            summary = summary[: max_chars - 3].rstrip() + "..."
        return summary

    def _try_llm_summary(
        self,
        state: InterviewState,
        span: list[ChatMessage],
        prior_summary: str,
        max_chars: int,
    ) -> str | None:
        """Uses configured live LLM to summarize older turns factually when non-mock."""
        if settings.llm_provider.lower() == "mock":
            return None

        try:
            from designdojo.llm.client import get_llm_client

            client = get_llm_client()
            if client.provider == "mock":
                return None

            span_lines = [
                f"[{m.sender or m.role}]: {' '.join(m.content.split())[:280]}" for m in span
            ]
            user_payload = (
                f"Prior compacted memory:\n{prior_summary or '(none)'}\n\n"
                f"Banked state: stage={state.stage}, "
                f"scale={state.requirements.scaleEstimates}, "
                f"components={state.componentsMentioned}, "
                f"unresolved={state.unresolvedQuestions}\n\n"
                f"Turns to compact:\n" + "\n".join(span_lines)
            )
            system_prompt = (
                "You are a neutral transcript compactor for DesignDojo. Summarize the prior "
                "memory and newly aged turns into <= 160 words of crisp bullet points. "
                "Preserve exact candidate numbers, component choices, stated trade-offs, and "
                "open questions. NEVER invent facts, NEVER evaluate or score the candidate."
            )
            resp = client.generate(
                messages=[{"role": "user", "content": user_payload}],
                system_prompt=system_prompt,
                temperature=settings.memory_compactor_temperature,
                max_tokens=settings.memory_compactor_max_tokens,
            )
            text = resp.content.strip()
            if text:
                return text[:max_chars]
        except Exception as exc:
            logger.debug("LLM compaction fallback to deterministic summary: %s", exc)
        return None

    def compact_messages(
        self,
        state: InterviewState,
        keep_recent_messages: int | None = None,
        compact_threshold: int | None = None,
        force: bool = False,
    ) -> bool:
        """Compacts aged messages into `state.memory.summary` without mutating `state.messages`."""
        keep_n = (
            settings.memory_keep_recent_messages
            if keep_recent_messages is None
            else max(1, keep_recent_messages)
        )
        threshold = (
            settings.memory_compact_threshold
            if compact_threshold is None
            else max(keep_n + 1, compact_threshold)
        )
        max_chars = settings.memory_max_summary_chars

        total_msgs = len(state.messages)
        start_idx = max(0, min(state.memory.compacted_up_to_index, total_msgs))
        uncompacted = total_msgs - start_idx

        if not force and uncompacted < threshold:
            return False

        new_cutoff = total_msgs - keep_n
        if new_cutoff <= start_idx:
            return False

        span = state.messages[start_idx:new_cutoff]
        prior = state.memory.summary

        llm_summary = self._try_llm_summary(state, span, prior, max_chars)
        summary = llm_summary or self._summarize_deterministic(state, span, prior, max_chars)

        state.memory.summary = summary
        state.memory.compacted_up_to_index = new_cutoff
        state.memory.compaction_count += 1
        state.memory.last_compacted_turn = state.turnCount
        return True

    def process(self, state: InterviewState, force: bool = False) -> InterviewState:
        """Runs tool-output clearing followed by rolling message compaction."""
        self.clear_stale_tool_outputs(state, force=force)
        self.compact_messages(state, force=force)
        return state

    def build_prompt_memory(
        self,
        state: InterviewState,
        exclude_last: bool = True,
        keep_recent_messages: int | None = None,
    ) -> tuple[str, list[dict[str, str]]]:
        """Builds (compacted_summary, recent_messages) for specialist LLM prompts."""
        keep_n = (
            settings.memory_keep_recent_messages
            if keep_recent_messages is None
            else max(1, keep_recent_messages)
        )
        end_idx = max(0, len(state.messages) - 1) if exclude_last else len(state.messages)
        start_idx = max(state.memory.compacted_up_to_index, end_idx - keep_n)
        start_idx = min(start_idx, end_idx)

        recent = [
            {"role": m.role, "content": m.content} for m in state.messages[start_idx:end_idx]
        ]
        return state.memory.summary, recent


memory_worker = MemoryCompactorWorker()
