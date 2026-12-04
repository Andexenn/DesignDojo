"""Unified live-speech Slot-1 renderer & OutputGuard fence for panel speakers.

Architectural invariant ("Code decides. The LLM renders."):
Code workers and Moderator decide routing, stage gates (C6), active skills,
and the structured intent draft. This module loads centralized Markdown prompts
for `architect`, `skeptic`, and `moderator`, optionally renders natural phrasing
via `UniversalLLMClient`, and fences every live utterance through `OutputGuard`.
"""

from __future__ import annotations

import logging
from typing import Any

from designdojo.config import settings
from designdojo.graph.output_guard import output_guard
from designdojo.graph.workers.memory_compactor import memory_worker
from designdojo.llm.client import get_llm_client
from designdojo.models.state import AgentId, InterviewState
from designdojo.prompts import prompt_registry
from designdojo.skills.registry import skill_registry

logger = logging.getLogger("designdojo.panel_renderer")


class PanelRenderer:
    """Renders code-decided specialist/moderator intents through prompts + OutputGuard."""

    def __init__(self) -> None:
        self._llm_override: Any = None

    def _get_llm(self) -> Any:
        if self._llm_override is not None:
            return self._llm_override
        return get_llm_client(task="interviewer")

    @property
    def llm(self) -> Any:
        return self._get_llm()

    @llm.setter
    def llm(self, client: Any) -> None:
        self._llm_override = client

    def build_prompt(
        self,
        *,
        speaker: AgentId,
        state: InterviewState,
        problem_data: dict[str, Any],
        intent_draft: str = "",
        active_skill: str | None = None,
        extra_vars: dict[str, str] | None = None,
    ) -> str:
        """Assembles the 100% session-static system prompt from `prompts/<speaker>.md`.

        Volatile turn state, active skills, and code-decided intent anchors are placed in
        `build_turn_message(...)` at the tail of `messages` for KV prefix-cache stability.
        """
        _ = (intent_draft, active_skill, extra_vars)
        title = problem_data.get("title", "System Design Challenge")
        prompt = problem_data.get("prompt", "")

        system_prompt = prompt_registry.render(
            speaker,
            problem_title=title,
            problem_prompt=prompt,
        )

        if state.memory.summary:
            system_prompt += f"\n\n### COMPACTED PRIOR CONTEXT\n{state.memory.summary}\n"

        return system_prompt

    def build_turn_message(
        self,
        *,
        speaker: AgentId,
        state: InterviewState,
        user_message: str,
        intent_draft: str,
        active_skill: str | None = None,
        max_questions: int | None = None,
        extra_vars: dict[str, str] | None = None,
    ) -> str:
        """Assembles the volatile per-turn context tail sent as the final user turn."""
        extras = extra_vars or {}
        sections: list[str] = []

        if speaker == "moderator":
            mod_skill = extras.get("moderator_skill", active_skill or "none")
            sections.append(
                "### CURRENT TURN INTENT (DECIDED BY CODE)\n"
                f"- **Current Stage:** {extras.get('stage', state.stage)}\n"
                f"- **Next Speaker:** {extras.get('next_speaker', state.lastSpeaker)}\n"
                f"- **Active Moderator Skill:** {mod_skill}\n"
                f"- **Code Routing Rationale:** {extras.get('routing_reason', '')}"
            )
        else:
            banked_scale = ", ".join(state.requirements.scaleEstimates) or "None yet"
            components = ", ".join(state.componentsMentioned) or "None yet"
            whiteboard = state.whiteboard.strip() or "Empty"
            state_lines = [
                "### CURRENT TURN STATE",
                f"- **Stage:** {state.stage}",
            ]
            if speaker == "skeptic":
                scenario = extras.get("active_scenario", state.activeScenario or "none")
                state_lines.append(f"- **Active Failure Scenario:** {scenario}")
            state_lines.extend(
                [
                    f"- **Banked Scale Estimates:** {banked_scale}",
                    f"- **Components Mentioned:** {components}",
                    f"- **Whiteboard Snapshot:** {whiteboard}",
                ]
            )
            sections.append("\n".join(state_lines))

        if active_skill:
            skill_obj = skill_registry.get_skill(speaker, active_skill)
            if skill_obj:
                sections.append(f"### ACTIVE SKILL DIRECTIVE\n{skill_obj.to_directive().strip()}")

        q_rule = (
            "strictly ZERO '?' questions (brief statement only — specialist asks the question)"
            if max_questions == 0
            else "strictly <= 1 '?' question"
        )
        sections.append(
            "### CODE-DECIDED INTENT ANCHOR\n"
            f"Render ONLY the intent below using {q_rule}; NEVER invent outside stages/topics "
            "or copy unrelated phrases from any exemplar:\n"
            f"{intent_draft}"
        )
        sections.append(f"### CANDIDATE MESSAGE\n{user_message or '(whiteboard)'}")
        return "\n\n".join(sections)

    def render_speaker(
        self,
        *,
        speaker: AgentId,
        state: InterviewState,
        user_message: str,
        problem_data: dict[str, Any],
        intent_draft: str,
        active_skill: str | None = None,
        require_floor_return: bool = True,
        max_questions: int | None = None,
        extra_vars: dict[str, str] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """Renders `intent_draft` via live LLM when configured and enforces `OutputGuard`."""
        system_prompt = self.build_prompt(
            speaker=speaker,
            state=state,
            problem_data=problem_data,
        )
        turn_user_message = self.build_turn_message(
            speaker=speaker,
            state=state,
            user_message=user_message,
            intent_draft=intent_draft,
            active_skill=active_skill,
            max_questions=max_questions,
            extra_vars=extra_vars,
        )

        client = self._get_llm()
        rendered = intent_draft
        model_name = f"deterministic-{speaker}"
        provider_name = "rule"
        usage: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        context_prompt_tokens = 0
        llm_latency_ms = 0.0
        llm_tokens_per_sec = 0.0
        retries_used = 0
        initial_violations: list[str] = []
        llm_error: dict[str, str] | None = None
        max_retries = max(0, int(settings.output_guard_max_retries))

        if client.provider != "mock" and not state.budgetDegraded:
            try:
                _, history = memory_worker.build_prompt_memory(state, exclude_last=True)
                messages = [*history, {"role": "user", "content": turn_user_message}]
                resp = client.generate(
                    messages=messages,
                    system_prompt=system_prompt,
                    temperature=settings.analyst_temperature,
                    max_tokens=settings.analyst_max_tokens,
                )
                model_name = resp.model
                provider_name = resp.provider
                usage = dict(resp.usage or usage)
                context_prompt_tokens = int(usage.get("prompt_tokens", 0) or 0)
                llm_latency_ms += float(getattr(resp, "latency_ms", 0.0) or 0.0)
                if float(getattr(resp, "tokens_per_sec", 0.0) or 0.0) > 0:
                    llm_tokens_per_sec = float(getattr(resp, "tokens_per_sec", 0.0))
                rendered = resp.content.strip()

                if rendered:
                    # Bounded OutputGuard regeneration loop (EC-011) before static fallback
                    if settings.output_guard_enabled and max_retries > 0:
                        pre_check = output_guard.check(
                            rendered,
                            speaker=speaker,
                            stage=state.stage,
                            user_message=user_message,
                            active_skill=active_skill,
                            require_floor_return=require_floor_return,
                            max_questions=max_questions,
                        )
                        while not pre_check.passed and retries_used < max_retries:
                            for v in pre_check.violations:
                                if v not in initial_violations:
                                    initial_violations.append(v)
                            retries_used += 1
                            retry_hint = output_guard.build_retry_instruction(
                                violations=pre_check.violations,
                                speaker=speaker,
                                require_floor_return=require_floor_return,
                                max_questions=max_questions,
                            )
                            retry_msgs = [
                                *messages,
                                {"role": "assistant", "content": rendered},
                                {"role": "user", "content": retry_hint},
                            ]
                            retry_resp = client.generate(
                                messages=retry_msgs,
                                system_prompt=system_prompt,
                                temperature=0.0,
                                max_tokens=settings.analyst_max_tokens,
                            )
                            r_usage = retry_resp.usage or {}
                            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                                usage[k] = usage.get(k, 0) + int(r_usage.get(k, 0))
                            llm_latency_ms += float(getattr(retry_resp, "latency_ms", 0.0) or 0.0)
                            if float(getattr(retry_resp, "tokens_per_sec", 0.0) or 0.0) > 0:
                                llm_tokens_per_sec = float(
                                    getattr(retry_resp, "tokens_per_sec", 0.0)
                                )
                            if not retry_resp.content.strip():
                                rendered = ""
                                break
                            rendered = retry_resp.content.strip()
                            pre_check = output_guard.check(
                                rendered,
                                speaker=speaker,
                                stage=state.stage,
                                user_message=user_message,
                                active_skill=active_skill,
                                require_floor_return=require_floor_return,
                                max_questions=max_questions,
                            )
                else:
                    # Honest telemetry: thinking-budget exhaustion / empty LLM reply must flow
                    # through OutputGuard as `empty_output` instead of silently hiding fallback.
                    initial_violations.append("empty_output")
                    llm_error = {
                        "kind": "empty_output",
                        "provider": str(client.provider),
                        "model": str(client.model),
                        "message": "The model returned an empty response.",
                    }
            except Exception as exc:
                logger.warning(
                    "PanelRenderer LLM fallback for speaker=%s (%s); using code intent.",
                    speaker,
                    exc,
                )
                model_name = getattr(client, "model", model_name)
                provider_name = getattr(client, "provider", "error")
                llm_error = {
                    "kind": "llm_unavailable",
                    "provider": str(provider_name),
                    "model": str(model_name),
                    "message": str(exc)[:300],
                }
                rendered = ""
                initial_violations.append("llm_call_error")

        guard_res = output_guard.validate_and_enforce(
            rendered,
            speaker=speaker,
            stage=state.stage,
            user_message=user_message,
            active_skill=active_skill,
            require_floor_return=require_floor_return,
            max_questions=max_questions,
            fallback_text=intent_draft,
        )
        meta: dict[str, Any] = {
            "model": model_name,
            "provider": provider_name,
            "usage": usage,
            "context_prompt_tokens": context_prompt_tokens,
            "llm_latency_ms": round(llm_latency_ms, 1),
            "llm_tokens_per_sec": round(llm_tokens_per_sec, 1),
            "system_prompt": system_prompt,
            "turn_context": turn_user_message,
            "active_skill": active_skill,
            "llm_error": llm_error,
            "output_guard": {
                "passed": guard_res.passed,
                "repaired": guard_res.repaired,
                "violations": [
                    v
                    for v in guard_res.violations
                    if not (
                        llm_error
                        and v in ("empty_output", "c2_missing_floor_return")
                    )
                ],
                "initial_violations": initial_violations,
                "question_count": guard_res.question_count,
                "word_count": guard_res.word_count,
                "retries_used": retries_used,
            },
        }
        return guard_res.text, meta


panel_renderer = PanelRenderer()
