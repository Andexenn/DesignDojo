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
        return get_llm_client()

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
        intent_draft: str,
        active_skill: str | None = None,
        extra_vars: dict[str, str] | None = None,
    ) -> str:
        """Assembles prefix-cache-ordered prompt from `prompts/<speaker>.md`."""
        title = problem_data.get("title", "System Design Challenge")
        prompt = problem_data.get("prompt", "")
        banked_scale = ", ".join(state.requirements.scaleEstimates) or "None yet"
        components = ", ".join(state.componentsMentioned) or "None yet"
        whiteboard = state.whiteboard.strip() or "Empty"

        variables: dict[str, Any] = {
            "problem_title": title,
            "problem_prompt": prompt,
            "stage": state.stage,
            "banked_scale": banked_scale,
            "components_mentioned": components,
            "whiteboard": whiteboard,
            **(extra_vars or {}),
        }
        if speaker == "skeptic":
            variables.setdefault("active_scenario", state.activeScenario or "none")

        system_prompt = prompt_registry.render(speaker, **variables)

        if state.memory.summary:
            system_prompt += f"\n\n### COMPACTED PRIOR CONTEXT\n{state.memory.summary}\n"

        if active_skill:
            skill_obj = skill_registry.get_skill(speaker, active_skill)
            if skill_obj:
                system_prompt += f"\n\n### ACTIVE SKILL DIRECTIVE\n{skill_obj.to_directive()}\n"

        system_prompt += (
            "\n\n### CODE-DECIDED INTENT ANCHOR\n"
            "Preserve the exact engineering facts, numbers, stance, key framing phrases, "
            "and single-question count (strictly <= 1 '?') of this code intent:\n"
            f"{intent_draft}\n"
        )
        return system_prompt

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
        extra_vars: dict[str, str] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """Renders `intent_draft` via live LLM when configured and enforces `OutputGuard`."""
        system_prompt = self.build_prompt(
            speaker=speaker,
            state=state,
            problem_data=problem_data,
            intent_draft=intent_draft,
            active_skill=active_skill,
            extra_vars=extra_vars,
        )

        client = self._get_llm()
        rendered = intent_draft
        model_name = f"deterministic-{speaker}"
        provider_name = "rule"
        usage: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

        if client.provider != "mock":
            try:
                _, history = memory_worker.build_prompt_memory(state, exclude_last=True)
                messages = [*history, {"role": "user", "content": user_message or "(whiteboard)"}]
                resp = client.generate(
                    messages=messages,
                    system_prompt=system_prompt,
                    temperature=settings.analyst_temperature,
                    max_tokens=settings.analyst_max_tokens,
                )
                if resp.content.strip():
                    rendered = resp.content.strip()
                    model_name = resp.model
                    provider_name = resp.provider
                    usage = resp.usage
            except Exception as exc:
                logger.warning(
                    "PanelRenderer LLM fallback for speaker=%s (%s); using code intent.",
                    speaker,
                    exc,
                )

        guard_res = output_guard.validate_and_enforce(
            rendered,
            speaker=speaker,
            stage=state.stage,
            user_message=user_message,
            active_skill=active_skill,
            require_floor_return=require_floor_return,
            fallback_text=intent_draft,
        )
        meta: dict[str, Any] = {
            "model": model_name,
            "provider": provider_name,
            "usage": usage,
            "system_prompt": system_prompt,
            "active_skill": active_skill,
            "output_guard": {
                "passed": guard_res.passed,
                "repaired": guard_res.repaired,
                "violations": guard_res.violations,
                "question_count": guard_res.question_count,
                "word_count": guard_res.word_count,
            },
        }
        return guard_res.text, meta


panel_renderer = PanelRenderer()
