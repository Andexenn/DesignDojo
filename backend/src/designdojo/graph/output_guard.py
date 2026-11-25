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
from designdojo.models.state import AgentId, Stage
from designdojo.skills.registry import skill_registry

logger = logging.getLogger("designdojo.output_guard")

# C9: Evaluative praise & premature scoring vocabulary (banned outside WRAP_UP scorecard)
BANNED_PRAISE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:good|great|excellent|nice|smart|strong|solid|impressive|brilliant|awesome)"
        r"\s+(?:point|question|catch|design|choice|answer|job|work|thinking|instinct|approach)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:well done|you nailed|perfect answer|fantastic job|great instinct)\b",
        re.IGNORECASE,
    ),
)

MID_INTERVIEW_SCORE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b[1-5]\s*/\s*5\b"),
    re.compile(r"\bscore\s*:\s*\d+\b", re.IGNORECASE),
    re.compile(r"\b(?:white|yellow|green|blue|black)\s+belt\b", re.IGNORECASE),
)

# DEV-008: Guess-solicitation phrasings strictly forbidden when deny_out_of_bank fires
DEV_008_GUESS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:take a|make a|your best|give me a)\s+(?:guess|shot)\b", re.IGNORECASE),
    re.compile(r"\bwhat do you think\b", re.IGNORECASE),
    re.compile(r"\bguess what\b", re.IGNORECASE),
)

# C2: Generic rhetorical tail questions banned by _conventions.md
RHETORICAL_QUESTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bmake sense\s*\?", re.IGNORECASE),
    re.compile(r"\bdoes that sound good\s*\?", re.IGNORECASE),
    re.compile(r"\bsound(?:s)? good\s*\?", re.IGNORECASE),
    re.compile(r"\bshall we proceed\s*\?", re.IGNORECASE),
)

# C2: Legal imperative / yielding floor-return cues that do not require a '?'
# (e.g. C2 Form #3 "Reconcile or amend." or stage-completion yield to high-level architecture)
IMPERATIVE_HANDBACK_RE = re.compile(
    r"\b(?:reconcile|walk me through|state your|survey the high[- ]level|"
    r"move to high[- ]level|sketch your|take it from here|over to you)\b",
    re.IGNORECASE,
)

# C1: Unsolicited invented specs / panel-derived rate math
INVENTED_SPEC_RE = re.compile(
    r"\b\d+[\d,.]*\s*(?:[kmb]\b|rps|qps|tps|ms\b|gb\b|tb\b|pb\b|cores?|servers?|regions?|usd)\b",
    re.IGNORECASE,
)
PANEL_DERIVED_RATE_RE = re.compile(
    r"\b\d+[\d,.]*\s*(?:writes?|reads?)\s*(?:/|per)\s*sec(?:ond)?\b",
    re.IGNORECASE,
)

# Numeric/metric token extractor for verbatim bank diff checks
METRIC_TOKEN_RE = re.compile(
    r"\b\d+[\d,.]*(?:\+|%|[KkMmBb]\b|:\d+|\s*(?:ms|s|sec|years?|days?|months?|hours?|x))",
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
    ) -> OutputGuardResult:
        """Evaluates rendered speech against all runtime contract invariants without mutating."""
        text = rendered_text.strip()
        violations: list[str] = []
        word_count = len(text.split())
        question_count = text.count("?")
        provenance = (bank_data or {}).get("provenance")

        if not text:
            violations.append("empty_output")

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

        # 3. C2: Single focused floor-return question (no bursts, no rhetorical fillers)
        if stage != "WRAP_UP" and speaker != "hiring_manager":
            if question_count > 1:
                violations.append(f"c2_multiple_questions:{question_count}")
            elif (
                require_floor_return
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

        # 6. C1: No panel-derived QPS/RPS arithmetic in CLARIFYING unless present in bank/candidate
        if stage == "CLARIFYING" and speaker == "analyst":
            bank_answer_str = str((bank_data or {}).get("answer") or "").lower()
            user_lower = user_message.lower()
            for m in PANEL_DERIVED_RATE_RE.finditer(text):
                snippet = m.group(0).lower()
                if snippet not in bank_answer_str and snippet not in user_lower:
                    violations.append(f"c1_panel_derived_math:{snippet}")
                    break

        return OutputGuardResult(
            text=text,
            passed=len(violations) == 0,
            repaired=False,
            violations=violations,
            provenance=provenance,
            question_count=question_count,
            word_count=word_count,
        )

    def _build_safe_fallback(
        self,
        *,
        speaker: AgentId,
        active_skill: str | None,
        bank_data: dict[str, Any] | None,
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
