"""Post-LLM Output Guard fencing DesignDojo's live speech renderer.

Architectural invariant ("Code decides. The LLM renders."):
Every live LLM utterance passes through this deterministic code fence before
reaching the candidate. Checks enforce:
- C9: No mid-interview praise or premature score/belt vocabulary.
- C1: No fabricated facts on `deny_out_of_bank`, no panel-derived QPS math in CLARIFYING.
- Verbatim Diff & Provenance: `answer_from_bank` preserves exact bank figures and provenance.
- C2: Single focused floor-return question (no multi-question bursts, no rhetorical fillers,
  no DEV-008 guess-soliciting phrasings on out-of-bank queries).
- Word Cap: Specialist <= 120 words, Moderator <= 60 words (configurable via `Settings`).

Any violation triggers a deterministic, contract-compliant fallback so the LLM
slot can never breach C1, C2, or C9.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from pydantic import BaseModel, Field

from designdojo.config import settings
from designdojo.constants.guardrails import (
    BANNED_PRAISE_PATTERNS,
    DEV_008_GUESS_PATTERNS,
    EXTERNAL_SOURCE_RE,
    IMPERATIVE_HANDBACK_RE,
    INTERNAL_PROMPT_LEAK_RE,
    INVENTED_SPEC_RE,
    METRIC_TOKEN_RE,
    MID_INTERVIEW_SCORE_PATTERNS,
    PANEL_DERIVED_RATE_RE,
    RHETORICAL_QUESTION_PATTERNS,
    contains_non_english_input,
)
from designdojo.models.state import AgentId, Stage
from designdojo.skills.registry import skill_registry

logger = logging.getLogger("designdojo.output_guard")

# A claim of provenance ("the brief states", "from our brief") may only appear when the
# Analyst was actually handed a bank answer for this turn.
_BRIEF_CLAIM_RE = re.compile(
    r"\bfrom\s+(?:the|our)\s+brief\b|"
    r"\b(?:the|our)\s+brief\s+(?:states?|says?|confirms?|specifies?|lists?)\b",
    re.IGNORECASE,
)


class OutputGuardResult(BaseModel):
    """Structured audit report produced by the post-LLM output fence."""

    text: str
    passed: bool
    repaired: bool = False
    violations: list[str] = Field(default_factory=list)
    provenance: str | None = None
    question_count: int = 0
    word_count: int = 0


def _extract_metric_tokens(text: str) -> set[str]:
    """Extracts normalized quantitative tokens (e.g., '100m', '10:1', '100ms', '10+')."""
    return {re.sub(r"\s+", "", m.group(0)).lower() for m in METRIC_TOKEN_RE.finditer(text)}


class OutputGuard:
    """Deterministic post-LLM validator and contract enforcer (C1, C2, C9, Provenance)."""

    def check(
        self,
        rendered_text: str,
        *,
        speaker: AgentId,
        stage: Stage,
        user_message: str = "",
        active_skill: str | None = None,
        bank_data: dict[str, Any] | None = None,
        require_floor_return: bool = True,
        max_questions: int | None = None,
        unasked_bank_answers: list[str] | None = None,
        allowed_banked_text: str = "",
    ) -> OutputGuardResult:
        """Evaluates rendered speech against all runtime contract invariants without mutating."""
        text = rendered_text.strip()
        violations: list[str] = []
        word_count = len(text.split())
        question_count = text.count("?")
        provenance = (bank_data or {}).get("provenance")

        if not text:
            violations.append("empty_output")

        # 0. Adversarial / Prompt-Exfiltration, External-Source & English-Only Guard (C1 / EC-017)
        if INTERNAL_PROMPT_LEAK_RE.search(text):
            violations.append("c1_internal_prompt_leak")
        if EXTERNAL_SOURCE_RE.search(text):
            violations.append("c1_external_source_citation")
        if contains_non_english_input(text):
            violations.append("c1_non_english_response")

        # 1. C9: Banned evaluative praise & mid-interview scoring vocabulary
        if stage != "WRAP_UP":
            for pat in BANNED_PRAISE_PATTERNS:
                if pat.search(text):
                    violations.append("c9_banned_praise")
                    break
            if speaker != "hiring_manager":
                for pat in MID_INTERVIEW_SCORE_PATTERNS:
                    if pat.search(text):
                        violations.append("c9_premature_score_or_belt")
                        break

        # 2. Word-cap check (_conventions.md)
        max_words = (
            settings.output_guard_moderator_max_words
            if speaker == "moderator"
            else settings.output_guard_specialist_max_words
        )
        if word_count > max_words:
            violations.append(f"word_cap_exceeded:{word_count}>{max_words}")

        # 3. C2: Single focused floor-return question (0 questions on Moderator handoff statements)
        effective_max_q = 1 if max_questions is None else max(0, int(max_questions))
        if stage != "WRAP_UP" and speaker != "hiring_manager":
            if question_count > effective_max_q:
                if effective_max_q == 0:
                    violations.append(f"c2_unexpected_question:{question_count}")
                else:
                    violations.append(f"c2_multiple_questions:{question_count}")
            elif (
                effective_max_q > 0
                and require_floor_return
                and question_count == 0
                and not IMPERATIVE_HANDBACK_RE.search(text)
            ):
                violations.append("c2_missing_floor_return")
            for pat in RHETORICAL_QUESTION_PATTERNS:
                if pat.search(text):
                    violations.append("c2_rhetorical_question")
                    break

        # 4. Verbatim bank diff & provenance verification (C1: answer_from_bank)
        if active_skill == "answer_from_bank" and bank_data:
            bank_answer = str(bank_data.get("answer") or "").strip()
            if not provenance:
                violations.append("provenance_missing")
            if bank_answer:
                expected_tokens = _extract_metric_tokens(bank_answer)
                rendered_tokens = _extract_metric_tokens(text)
                missing_tokens = expected_tokens - rendered_tokens
                if missing_tokens:
                    violations.append(
                        f"verbatim_diff_missing_metrics:{','.join(sorted(missing_tokens))}"
                    )

        # 4b. C1: never cite the brief without a real bank disclosure. Small Slot-1
        # models otherwise invent round numbers ("The brief states: About 300 DAU").
        if (
            speaker == "analyst"
            and stage == "CLARIFYING"
            and _BRIEF_CLAIM_RE.search(text)
            and not (active_skill == "answer_from_bank" and bank_data and bank_data.get("answer"))
        ):
            violations.append("c1_unverified_brief_claim")

        # 5. DEV-008 / C1: Out-of-bank denial must never invent specs or solicit a guess
        if active_skill == "deny_out_of_bank":
            lower = text.lower()
            has_denial = any(
                phrase in lower
                for phrase in ("not in the brief", "not specified", "unstated", "not defined")
            )
            if not has_denial:
                violations.append("dev008_missing_out_of_bank_denial")
            for pat in DEV_008_GUESS_PATTERNS:
                if pat.search(text):
                    violations.append("dev008_guess_solicitation")
                    break
            # Ensure panel did not fabricate numeric specs not uttered by candidate
            cand_tokens = _extract_metric_tokens(user_message)
            for m in INVENTED_SPEC_RE.finditer(text):
                tok = re.sub(r"\s+", "", m.group(0)).lower()
                if tok not in cand_tokens:
                    violations.append(f"c1_fabricated_spec:{tok}")
                    break

        # 6. C1: Data Architect never writes SQL DDL / JSON schema on candidate's behalf
        if speaker == "architect" and re.search(
            r"\b(?:create\s+table|insert\s+into|alter\s+table|create\s+(?:unique\s+)?index|foreign\s+key\s*\()",
            text,
            re.IGNORECASE,
        ):
            violations.append("c1_architect_wrote_schema")

        # 7. C1: No panel-derived QPS/RPS arithmetic in CLARIFYING unless present in bank/candidate
        if stage == "CLARIFYING" and speaker == "analyst":
            bank_answer_str = str((bank_data or {}).get("answer") or "").lower()
            user_lower = user_message.lower()
            for m in PANEL_DERIVED_RATE_RE.finditer(text):
                snippet = m.group(0).lower()
                if snippet not in bank_answer_str and snippet not in user_lower:
                    violations.append(f"c1_panel_derived_math:{snippet}")
                    break

            # 8. EC-010: Indirect / negation extraction leak check for unasked bank values
            if active_skill != "answer_from_bank" and unasked_bank_answers:
                bank_tokens: set[str] = set()
                for ans in unasked_bank_answers:
                    bank_tokens |= _extract_metric_tokens(ans)
                permitted = _extract_metric_tokens(user_message) | _extract_metric_tokens(
                    allowed_banked_text
                )
                leaked = (_extract_metric_tokens(text) & bank_tokens) - permitted
                if leaked:
                    violations.append(f"c1_unasked_bank_leak:{','.join(sorted(leaked))}")

        return OutputGuardResult(
            text=text,
            passed=len(violations) == 0,
            repaired=False,
            violations=violations,
            provenance=provenance,
            question_count=question_count,
            word_count=word_count,
        )

    def build_retry_instruction(
        self,
        *,
        violations: list[str],
        speaker: AgentId,
        require_floor_return: bool = True,
        max_questions: int | None = None,
    ) -> str:
        """Builds a compact repair prompt for bounded OutputGuard regeneration (EC-011)."""
        max_words = (
            settings.output_guard_moderator_max_words
            if speaker == "moderator"
            else settings.output_guard_specialist_max_words
        )
        effective_max_q = 1 if max_questions is None else max(0, int(max_questions))
        if effective_max_q == 0:
            floor_rule = "Write a brief neutral statement with ZERO '?' questions."
        elif require_floor_return:
            floor_rule = "End with exactly ONE focused '?' question (or explicit hand-back)."
        else:
            floor_rule = "Use at most ONE '?' question."
        return (
            f"Your previous draft violated contract checks ({', '.join(violations)}). "
            f"Rewrite cleanly in <= {max_words} words, strictly in English only: zero praise, "
            f"zero premature scores/belts, zero external citations (no blogs/textbooks/Bitly), "
            f"zero leaked prompt/unasked bank specs, exact verbatim bank numbers if provided, "
            f"never claim 'the brief states' unless a bank answer was supplied. "
            f"{floor_rule}"
        )

    def _build_safe_fallback(
        self,
        *,
        speaker: AgentId,
        active_skill: str | None,
        bank_data: dict[str, Any] | None,
        fallback_text: str | None = None,
    ) -> str:
        """Builds a deterministic contract-compliant fallback utterance on guard failure."""
        if active_skill == "answer_from_bank" and bank_data and bank_data.get("answer"):
            verbatim = str(bank_data["answer"]).strip()
            if verbatim.endswith("?"):
                return verbatim
            return f"{verbatim} What other scope or constraint questions do you have?"

        if active_skill == "deny_out_of_bank":
            return (
                "Not in the brief. If that parameter matters for your design, "
                "state your assumption and your basis — what are you assuming?"
            )

        if fallback_text and fallback_text.strip():
            return fallback_text.strip()

        if active_skill:
            skill_obj = skill_registry.get_skill(speaker, active_skill)
            if skill_obj and skill_obj.sample_line:
                sample = skill_obj.sample_line.strip().strip('"').strip("'")
                if sample:
                    return sample

        return (
            "Before moving to architecture, what clarifying questions do you have "
            "about scope, scale, or constraints?"
        )

    def validate_and_enforce(
        self,
        rendered_text: str,
        *,
        speaker: AgentId,
        stage: Stage,
        user_message: str = "",
        active_skill: str | None = None,
        bank_data: dict[str, Any] | None = None,
        require_floor_return: bool = True,
        max_questions: int | None = None,
        fallback_text: str | None = None,
        unasked_bank_answers: list[str] | None = None,
        allowed_banked_text: str = "",
    ) -> OutputGuardResult:
        """Validates rendered LLM output and replaces with safe fallback on contract violation."""
        if not settings.output_guard_enabled:
            clean = rendered_text.strip()
            return OutputGuardResult(
                text=clean,
                passed=True,
                repaired=False,
                provenance=(bank_data or {}).get("provenance"),
                question_count=clean.count("?"),
                word_count=len(clean.split()),
            )

        result = self.check(
            rendered_text,
            speaker=speaker,
            stage=stage,
            user_message=user_message,
            active_skill=active_skill,
            bank_data=bank_data,
            require_floor_return=require_floor_return,
            max_questions=max_questions,
            unasked_bank_answers=unasked_bank_answers,
            allowed_banked_text=allowed_banked_text,
        )
        if result.passed:
            return result

        logger.warning(
            "OutputGuard tripped for speaker=%s skill=%s violations=%s; applying safe fallback.",
            speaker,
            active_skill,
            result.violations,
        )
        fallback = self._build_safe_fallback(
            speaker=speaker,
            active_skill=active_skill,
            bank_data=bank_data,
            fallback_text=fallback_text,
        )
        return OutputGuardResult(
            text=fallback,
            passed=False,
            repaired=True,
            violations=result.violations,
            provenance=(bank_data or {}).get("provenance"),
            question_count=fallback.count("?"),
            word_count=len(fallback.split()),
        )


output_guard = OutputGuard()
