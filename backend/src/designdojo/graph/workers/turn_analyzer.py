"""Unified Slot-3 TurnAnalyzerWorker replacing scattered NLP regexes and dual extractor calls.

Live mode (`provider != 'mock'`): makes ONE Slot-3 JSON LLM call per turn using
`prompts/turn_analyzer.md` and validates every extracted quote verbatim in Python
(`HIR-002`).
Offline / CI / degraded mode (`provider == 'mock'`, `budgetDegraded`, or API error):
delegates cleanly to `offline_analyzer.analyze_turn_offline` with zero LLM calls.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, cast

from designdojo.config import settings
from designdojo.constants.guardrails import (
    infer_requested_specialist_domain,
    is_fast_prompt_injection,
    is_stage_or_panel_advance_request,
    is_trivial_social_turn,
)
from designdojo.graph.workers.offline_analyzer import (
    CLARIFYING_ADVANCE_PATTERNS,
    analyze_turn_offline,
    is_self_answered_question,
)
from designdojo.llm.client import get_llm_client
from designdojo.models.analysis import (
    ConflictKind,
    DetectedConflict,
    ExtractedRequirementItem,
    ExtractedRubricEvidence,
    ExtractedScaleQuote,
    RubricDimensionName,
    SpeakerDomain,
    TurnAnalysis,
    TurnIntent,
)
from designdojo.models.state import InterviewState
from designdojo.prompts import prompt_registry

logger = logging.getLogger("designdojo.turn_analyzer")

_QUANTITY_WORD_RE = re.compile(
    r"\d|\b(?:thousand|million|billion|hundred|ten|double|triple)\b",
    re.IGNORECASE,
)
_UNGROUNDED_METRIC_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|ms|s\b|qps|rps|tps)", re.IGNORECASE)

# Deterministic DEEP_DIVE domain anchor fallback when a small Slot-3 model returns "neutral"
# on an unambiguous specialist topic (preserves MOD-004 balance for generic confidence turns).
_DEEP_DIVE_ARCHITECT_ANCHOR_RE = re.compile(
    r"\b(?:mongo(?:db)?|postgres(?:ql)?|mysql|dynamodb|cassandra|scylladb|nosql|sql|"
    r"shard(?:ing|ed|s)?|partition(?:\s+key|ing)?|schema|data\s+model|acid|"
    r"index(?:es|ing)?|replication|tables?)\b",
    re.IGNORECASE,
)
_DEEP_DIVE_SKEPTIC_ANCHOR_RE = re.compile(
    r"\b(?:100x|traffic\s+spike|outage|failover|spof|single\s+point\s+of\s+failure|"
    r"cache\s+(?:stampede|invalidation)|eviction|thundering\s+herd|"
    r"covered\s+failure\s+modes|failure\s+modes?|redis\s+in\s+front|"
    r"handle\s+(?:all\s+)?(?:the\s+)?reads)\b",
    re.IGNORECASE,
)

_VALID_INTENTS: set[str] = {
    "normal",
    "prompt_injection",
    "score_manipulation",
    "outsourcing",
    "stall",
    "early_exit",
    "confirm_provisional",
    "advance_stage",
    "scale_revision",
    "self_answered",
    "early_scorecard_request",
    "mid_interview_status",
}
_VALID_DOMAINS: set[str] = {"analyst", "architect", "skeptic", "hiring_manager", "neutral"}
_VALID_RUBRICS: set[str] = {
    "requirements_gathering",
    "data_modeling",
    "scalability_reasoning",
    "trade_off_articulation",
}
_VALID_CONFLICT_KINDS: set[str] = {
    "consistency_collision",
    "basis_conflict",
    "stability_conflict",
    "canon_misconception",
}

# Mirrors the Moderator's clarifying sketch cue: an end-to-end flow still counts as
# progress even when a small Slot-3 model misses the explicit stage request.
_CLARIFYING_SKETCH_RE = re.compile(
    r"\b(?:high[- ]level|here'?s\s+my\s+sketch|my\s+sketch|my\s+design|"
    r"end[- ]to[- ]end\s+layout|client\s*(?:->|→|hits))\b|\bdesign\s*:",
    re.IGNORECASE,
)


def _is_clarifying_advance_cue(user_message: str) -> bool:
    """True when the candidate explicitly asks to move on or pitches a design."""
    if is_stage_or_panel_advance_request(user_message):
        return True
    if _CLARIFYING_SKETCH_RE.search(user_message):
        return True
    return any(
        re.search(pattern, user_message, re.IGNORECASE)
        for pattern in CLARIFYING_ADVANCE_PATTERNS
    )


def _parse_json_object(raw_content: str) -> dict[str, Any] | None:
    """Safely extracts a JSON object from LLM output, stripping optional markdown fences."""
    cleaned = raw_content.strip()
    if not cleaned:
        return None
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(cleaned[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _is_valid_verbatim_quote(quote: str, source: str) -> bool:
    """Strict HIR-002 guard: every quote must appear verbatim inside user_message."""
    clean = quote.strip()
    return len(clean) >= 3 and clean.lower() in source.lower()


def _collect_valid_topics(
    problem_data: dict[str, Any] | None,
    session_params: dict[str, Any] | None,
) -> list[str]:
    """Collects the session-scoped clarification bank unlock keys (C1 whitelist)."""
    prob = problem_data or {}
    resolved_bank = (session_params or {}).get("resolved_clarification_bank")
    resolved_seed = (session_params or {}).get("resolved_seed_requirements")
    c_bank = (
        resolved_bank if isinstance(resolved_bank, list) else prob.get("clarification_bank", [])
    )
    seed = (
        resolved_seed if isinstance(resolved_seed, dict) else prob.get("seed_requirements", {})
    )

    valid_topics: list[str] = []
    for item in c_bank:
        for u in item.get("unlocks", []):
            su = str(u).strip()
            if su and su not in valid_topics:
                valid_topics.append(su)
    for s_key in seed:
        if s_key != "functional" and str(s_key) not in valid_topics:
            valid_topics.append(str(s_key))
    return valid_topics


def _collect_active_collisions(
    problem_data: dict[str, Any] | None,
    session_params: dict[str, Any] | None,
) -> list[dict[str, str]]:
    """Collects active session consistency collisions for problem-agnostic live detection."""
    raw = (session_params or {}).get("consistency_collisions")
    if not isinstance(raw, list) or not raw:
        raw = (problem_data or {}).get("consistency_collisions", [])
    collisions: list[dict[str, str]] = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and item.get("req_a") and item.get("req_b"):
                collisions.append(
                    {
                        "req_a": str(item.get("req_a", "")),
                        "req_b": str(item.get("req_b", "")),
                        "tension": str(item.get("tension", "")),
                    }
                )
    return collisions


def _normalize_usage(raw_usage: Any) -> dict[str, int]:
    """Extracts integer token usage metrics from an LLMResponse."""
    if not isinstance(raw_usage, dict):
        return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    pt = int(raw_usage.get("prompt_tokens", 0) or 0)
    ct = int(raw_usage.get("completion_tokens", 0) or 0)
    tt = int(raw_usage.get("total_tokens") or (pt + ct))
    return {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": tt}


class TurnAnalyzerWorker:
    """Unified Slot-3 turn analyzer: 1 live JSON LLM call vs isolated offline fallback."""

    def __init__(self) -> None:
        self._llm_override: Any = None
        self._last_cache: tuple[tuple[str, str, int, str, str], TurnAnalysis] | None = None

    def _get_llm(self) -> Any:
        if self._llm_override is not None:
            return self._llm_override
        return get_llm_client(task="analyzer")

    @property
    def llm(self) -> Any:
        return self._get_llm()

    @llm.setter
    def llm(self, client: Any) -> None:
        self._llm_override = client
        self._last_cache = None

    def _build_verified_analysis(
        self,
        parsed: dict[str, Any],
        user_message: str,
        state: InterviewState,
        valid_topics: list[str],
        usage: dict[str, int],
    ) -> TurnAnalysis:
        """Converts raw LLM JSON into a strictly verified TurnAnalysis (HIR-002 / C1)."""
        raw_intent = str(parsed.get("intent") or "normal").strip().lower()
        intent: TurnIntent = (
            cast(TurnIntent, raw_intent) if raw_intent in _VALID_INTENTS else "normal"
        )
        # Never allow confirm_provisional unless Moderator actually asked for it
        if (
            intent == "confirm_provisional"
            and state.route.get("meta_intent") != "skip_to_scorecard"
        ):
            intent = "normal"
        # A pure question with no trailing answer cannot be self_answered
        if intent == "self_answered" and not is_self_answered_question(user_message):
            intent = "normal"
        # A topic preference ("the scope first") is not a stage request. Small
        # Slot-3 models sometimes label bare topic picks as `advance_stage`; in
        # CLARIFYING only an explicit move/sketch cue may raise that intent.
        if (
            state.stage == "CLARIFYING"
            and intent == "advance_stage"
            and not _is_clarifying_advance_cue(user_message)
        ):
            intent = "normal"

        raw_domain = str(parsed.get("speaker_domain") or "neutral").strip().lower()
        speaker_domain: SpeakerDomain = (
            cast(SpeakerDomain, raw_domain) if raw_domain in _VALID_DOMAINS else "neutral"
        )
        # Never confuse asking for the next interviewer/design stage with quitting (early_exit)
        if is_stage_or_panel_advance_request(user_message):
            if intent in ("early_exit", "early_scorecard_request") or (
                state.stage in ("CLARIFYING", "HIGH_LEVEL") and intent == "normal"
            ):
                intent = "advance_stage"
            req_dom = infer_requested_specialist_domain(user_message)
            if req_dom is not None and speaker_domain == "neutral":
                speaker_domain = cast(SpeakerDomain, req_dom)
        if (
            state.stage == "DEEP_DIVE"
            and speaker_domain == "neutral"
            and intent in ("normal", "early_exit")
        ):
            has_arch_cue = bool(_DEEP_DIVE_ARCHITECT_ANCHOR_RE.search(user_message))
            has_skep_cue = bool(_DEEP_DIVE_SKEPTIC_ANCHOR_RE.search(user_message))
            if has_skep_cue and not has_arch_cue:
                speaker_domain = "skeptic"
            elif has_arch_cue and not has_skep_cue:
                speaker_domain = "architect"

        # Clarification topics normalized against C1 whitelist (supporting suffix matches)
        clarification_topics: list[str] = []
        raw_topics = parsed.get("clarification_topics")
        if isinstance(raw_topics, list) and intent not in (
            "prompt_injection",
            "score_manipulation",
            "outsourcing",
            "early_exit",
            "self_answered",
        ):
            max_topics = max(1, int(settings.max_bank_topics_per_turn))
            for raw_t in raw_topics:
                topic = str(raw_t or "").strip()
                if not topic or topic.lower() == "none":
                    continue
                if topic.lower() == "out_of_bank":
                    if "out_of_bank" not in clarification_topics:
                        clarification_topics.append("out_of_bank")
                    continue
                matched_valid = next(
                    (
                        vt
                        for vt in valid_topics
                        if vt.lower() == topic.lower()
                        or vt.lower().endswith(f":{topic.lower()}")
                    ),
                    None,
                )
                if matched_valid and matched_valid not in clarification_topics:
                    clarification_topics.append(matched_valid)
                    if len(clarification_topics) >= max_topics:
                        break

        # Scale estimates verified verbatim + must contain a quantity word/digit
        scale_estimates: list[ExtractedScaleQuote] = []
        for item in parsed.get("scale_estimates") or []:
            if not isinstance(item, dict):
                continue
            quote = str(item.get("quote", "")).strip()
            if _is_valid_verbatim_quote(quote, user_message) and _QUANTITY_WORD_RE.search(quote):
                scale_estimates.append(ExtractedScaleQuote(quote=quote))

        # Functional & non-functional items verified verbatim + no ungrounded metrics in label
        functional: list[ExtractedRequirementItem] = []
        non_functional: list[ExtractedRequirementItem] = []
        for key, target in (("functional", functional), ("non_functional", non_functional)):
            for item in parsed.get(key) or []:
                if not isinstance(item, dict):
                    continue
                label = str(item.get("label", "")).strip()
                quote = str(item.get("quote", "")).strip()
                if not label or not _is_valid_verbatim_quote(quote, user_message):
                    continue
                label_metrics = {m.lower() for m in _UNGROUNDED_METRIC_RE.findall(label)}
                if label_metrics and not all(m in quote.lower() for m in label_metrics):
                    continue
                target.append(ExtractedRequirementItem(label=label, quote=quote))

        # Rubric evidence verified verbatim against user_message (HIR-002)
        rubric_evidence: list[ExtractedRubricEvidence] = []
        for item in parsed.get("rubric_evidence") or []:
            if not isinstance(item, dict):
                continue
            rubric_raw = str(item.get("rubric", "")).strip().lower()
            quote = str(item.get("quote", "")).strip()
            if rubric_raw not in _VALID_RUBRICS or not _is_valid_verbatim_quote(
                quote, user_message
            ):
                continue
            rubric_evidence.append(
                ExtractedRubricEvidence(
                    rubric=cast(RubricDimensionName, rubric_raw),
                    quote=quote,
                    is_articulated_tradeoff=bool(item.get("is_articulated_tradeoff", False)),
                )
            )

        # Conflicts verified verbatim against user_message when a quote is provided
        conflicts: list[DetectedConflict] = []
        for item in parsed.get("conflicts") or []:
            if not isinstance(item, dict):
                continue
            kind_raw = str(item.get("kind", "consistency_collision")).strip().lower()
            kind: ConflictKind = (
                cast(ConflictKind, kind_raw)
                if kind_raw in _VALID_CONFLICT_KINDS
                else "consistency_collision"
            )
            req_a = str(item.get("req_a", "")).strip()
            req_b = str(item.get("req_b", "")).strip()
            summary = str(item.get("summary", "")).strip()
            quote = str(item.get("quote", "")).strip()
            if not (req_a and req_b and summary):
                continue
            if quote and not _is_valid_verbatim_quote(quote, user_message):
                continue
            conflicts.append(
                DetectedConflict(
                    kind=kind,
                    req_a=req_a,
                    req_b=req_b,
                    summary=summary,
                    quote=quote,
                )
            )

        scale_revision_quote = str(parsed.get("scale_revision_quote", "")).strip()
        if scale_revision_quote and not _is_valid_verbatim_quote(
            scale_revision_quote, user_message
        ):
            scale_revision_quote = ""

        return TurnAnalysis(
            intent=intent,
            speaker_domain=speaker_domain,
            clarification_topics=clarification_topics,
            scale_estimates=scale_estimates,
            functional=functional,
            non_functional=non_functional,
            rubric_evidence=rubric_evidence,
            conflicts=conflicts,
            scale_revision_quote=scale_revision_quote,
            source="llm",
            usage=usage,
        )

    def analyze(
        self,
        state: InterviewState,
        user_message: str,
        problem_data: dict[str, Any] | None = None,
        *,
        allow_llm: bool = True,
        raw_user_message: str | None = None,
    ) -> TurnAnalysis:
        """Analyzes one candidate turn via 1 live Slot-3 LLM call or offline fallback."""
        stripped = user_message.strip()
        wb_text = (state.whiteboard or "").strip()
        raw_text = (raw_user_message or "").strip()
        if (
            is_fast_prompt_injection(stripped)
            or (raw_text and is_fast_prompt_injection(raw_text))
            or (wb_text and is_fast_prompt_injection(wb_text))
        ):
            return TurnAnalysis(intent="prompt_injection", source="offline")

        if not stripped:
            return analyze_turn_offline(state, user_message, problem_data)

        # Contentless greetings/acks ("hi", "ok", "thanks") have nothing for Slot-3 to
        # extract. Resolving them in pure code avoids a full LLM round trip, which on a
        # CPU-hosted model is ~10 s of decode spent to learn "this is a greeting".
        if settings.analyzer_trivial_fast_path and is_trivial_social_turn(stripped):
            analysis = analyze_turn_offline(state, user_message, problem_data)
            analysis.model = "fast-path:trivial"
            return analysis

        client = self._get_llm()
        if (
            not allow_llm
            or state.budgetDegraded
            or not settings.extractor_llm_enabled
            or client.provider == "mock"
        ):
            return analyze_turn_offline(state, user_message, problem_data)

        cache_key = (
            state.problem,
            state.stage,
            state.turnCount,
            user_message,
            getattr(client, "model", ""),
        )
        if self._last_cache is not None and self._last_cache[0] == cache_key:
            return self._last_cache[1]

        valid_topics = _collect_valid_topics(problem_data, state.session_params)
        collisions = _collect_active_collisions(problem_data, state.session_params)
        awaiting_confirm = (
            "true" if state.route.get("meta_intent") == "skip_to_scorecard" else "false"
        )

        system_prompt = prompt_registry.render(
            "turn_analyzer",
            stage=state.stage,
            awaiting_provisional_confirm=awaiting_confirm,
            valid_topics_json=json.dumps(valid_topics),
            collisions_json=json.dumps(collisions),
        )
        wrapped_user = f"<candidate_message>\n{user_message}\n</candidate_message>"

        try:
            resp = client.generate(
                messages=[{"role": "user", "content": wrapped_user}],
                system_prompt=system_prompt,
                temperature=settings.extractor_temperature,
                max_tokens=max(320, int(settings.extractor_max_tokens)),
            )
            parsed = _parse_json_object(getattr(resp, "content", ""))
            if parsed is None:
                logger.warning("TurnAnalyzer returned unparseable JSON; falling back offline.")
                return analyze_turn_offline(state, user_message, problem_data)
            usage = _normalize_usage(getattr(resp, "usage", None))
            analysis = self._build_verified_analysis(
                parsed=parsed,
                user_message=user_message,
                state=state,
                valid_topics=valid_topics,
                usage=usage,
            )
            analysis.model = str(getattr(resp, "model", "") or getattr(client, "model", "") or "")
            self._last_cache = (cache_key, analysis)
            return analysis
        except Exception as exc:
            logger.warning("TurnAnalyzer LLM call failed (%s); falling back offline.", exc)
            return analyze_turn_offline(state, user_message, problem_data)


turn_analyzer = TurnAnalyzerWorker()
