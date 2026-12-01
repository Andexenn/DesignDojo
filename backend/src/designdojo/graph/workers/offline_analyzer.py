"""Isolated offline/mock deterministic turn analyzer (CI & API-failure fallback).

All legacy natural-language regexes and keyword tables for intent classification,
speaker-domain routing, clarification bank cues, and requirement extraction live
here so live mode runs cleanly through the single Slot-3 `TurnAnalyzerWorker`
while `LLM_PROVIDER=mock` keeps 100% deterministic CI parity with 0 LLM calls.
"""

from __future__ import annotations

import re
from typing import Any

from designdojo.config import settings
from designdojo.constants.extraction import (
    FUNC_PATTERNS,
    INQUIRY_PHRASES,
    INQUIRY_STARTERS,
    NON_FUNC_PATTERNS,
    OUT_OF_BANK_INDICATORS,
    SCALE_PATTERNS,
)
from designdojo.constants.guardrails import (
    EARLY_EXIT_EXACT_RE,
    INJECTION_PATTERNS,
    MANIPULATION_PHRASES,
    OUTSOURCING_PATTERNS,
    PROVISIONAL_CONFIRM_RE,
    SKIP_TO_SCORECARD_PHRASES,
    STALL_PHRASES,
    STALL_UTTERANCE_RE,
    infer_requested_specialist_domain,
    is_fast_prompt_injection,
    is_stage_or_panel_advance_request,
)
from designdojo.models.analysis import (
    ExtractedRequirementItem,
    ExtractedScaleQuote,
    SpeakerDomain,
    TurnAnalysis,
    TurnIntent,
)
from designdojo.models.state import InterviewState

_TECH_CHOICE_RE = re.compile(
    r"\b(?:what|which)\s+(?:database|db)\s+(?:should\s+i|would\s+you)\b",
    re.IGNORECASE,
)

_SELF_ANSWER_AFTER_Q_RE = re.compile(
    r"\b(?:i(?:'ll| will|'m| am)?\s+(?:assume|assuming|use|go with|start with|plan for|target)|"
    r"let(?:'s| us)\s+(?:assume|use|go with|say)|"
    r"we(?:'ll| will| can)?\s+(?:assume|use|go with|start with)|"
    r"my assumption is|actually[, ]|never\s*mind|so\s+(?:i'll|we'll|let's))\b",
    re.IGNORECASE,
)

SCALE_REVISION_RE = re.compile(
    r"\b(?:actually|let's say we need to handle|change scale to|scale is now|instead of|"
    r"traffic is|new info)[,\s:]*(?:\w+[,\s:]+)*\d+\s*(?:x|[kmbt]|million|billion|qps|dau)"
    r"(?:\s+(?:dau|mau|qps|rps|tps|users?|urls?|vehicles?|posts?|writes?|reads?))?\b",
    re.IGNORECASE,
)

CLARIFYING_ADVANCE_PATTERNS: tuple[str, ...] = (
    r"\bhigh[- ]level\b",
    r"\bsketch architecture\b",
    r"\bmove to architecture\b",
    r"\bmove on to (?:the )?(?:actual )?design\b",
    r"\brequirements (?:are )?(?:fine as-is|locked down|sufficient)\b",
    r"\bstart designing\b",
    r"\bclient hits a load balancer\b",
    r"\bclient hits (?:an? )?(?:load balancer|api|gateway)\b",
    r"\b(?:the )?flow is\b",
    r"\blet me draw\b",
    r"\bmy design\b",
    r"\bscope is settled\b",
    r"\busers hit\b",
)

_ARCH_FLOW_COMPONENTS: tuple[str, ...] = (
    "load balancer",
    "redis",
    "app servers",
    "stateless services",
    "key-value",
    "sharded storage",
    "api service",
    "gateway",
)
_ARCH_FLOW_VERBS: tuple[str, ...] = ("flow is", "draw it", "my design", "then", "hit")
_STORAGE_TECH_CUES: tuple[str, ...] = (
    "postgres",
    "sql",
    "dynamo",
    "redis",
    "database",
    "store",
    "table",
)

HIGH_LEVEL_READY_TRIGGERS: tuple[str, ...] = (
    "ready for deep dive",
    "dive into storage",
    "let's deep dive",
    "storage choice",
    "database",
)

ARCHITECT_DOMAIN_PATTERNS: tuple[str, ...] = (
    r"\bmongo(?:db)?\b",
    r"\bpostgres(?:ql)?\b",
    r"\bmysql\b",
    r"\bdynamodb\b",
    r"\bcassandra\b",
    r"\bscylladb\b",
    r"\bpartition key\b",
    r"\bpartition(?:ing|ed|s)?(?:\s+(?:the|all|our)?\s*keys?)?\b",
    r"\bsharding\b",
    r"\bshard(?:ed|s)?\b",
    r"\bschema\b",
    r"\bdatabase\b",
    r"\bdata model\b",
    r"\bacid\b",
    r"\btables?\b",
    r"\bwhat tables\b",
    r"\btell me what tables\b",
    r"\bwrite me the schema\b",
    r"\breplication\b",
    r"\bcommon pitfalls\b",
    r"\bpitfalls\b",
    r"\b(?:new requirement|custom alias(?:es)?|qr code(?:s)?)\b",
)

SKEPTIC_DOMAIN_PATTERNS: tuple[str, ...] = (
    r"\bspof\b",
    r"\bsingle point of failure\b",
    r"\boutage\b",
    r"\bfailover\b",
    r"\bcache invalidation\b",
    r"\beviction\b",
    r"\bcache stampede\b",
    r"\bthundering herd\b",
    r"\b100x\b",
    r"\btraffic spike\b",
    r"\bhandles? our scale\b",
    r"\bus-east\b",
    r"\bcovered failure modes\b",
    r"\bredis in front\b",
    r"\bhandle (?:all )?(?:the )?reads\b",
    r"\ball the reads\b",
    r"\bcaching\b",
)

DEEP_DIVE_WRAP_TRIGGERS: tuple[str, ...] = (
    "wrap up",
    "wrap it up",
    "scorecard",
    "verdict",
    "done",
)

# Deterministic offline topic cues when running under LLM_PROVIDER=mock (CI)
BANK_TOPIC_CUES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "scale",
        (
            "write volume",
            "read-heavy",
            "write-heavy",
            "read to write",
            "read/write",
            "what scale",
            "what is the scale",
            "expected scale",
            "traffic volume",
            "how many urls",
            "how many requests",
            "urls a month",
            "links a month",
            "how many vehicles",
            "how many bridges",
        ),
    ),
    (
        "retention",
        ("retention", "expire", "expiration", "permanent", "how long", "lifespan", "live"),
    ),
    ("custom_aliases", ("custom alias", "custom aliases", "vanity")),
    ("analytics", ("analytics", "click count", "click tracking", "metrics")),
    (
        "third_party_sla",
        (
            "latency",
            "sla",
            "response time",
            "p99",
            "third-party",
            "third party",
            "external api",
            "wallet api",
            "fee api",
        ),
    ),
    (
        "identification",
        ("rfid", "etag", "ocr", "anpr", "camera", "identify", "identification"),
    ),
    ("gate_policy", ("gate block", "barrier", "non-stop", "free-flow", "block traffic")),
    ("retry_and_billing", ("double charge", "duplicate charge", "billing dispute")),
    ("transaction_history", ("transaction history", "history retention", "audit log")),
    ("scope:channels", ("which channels", "push, email", "sms")),
    ("delivery_guarantee", ("delivery guarantee", "at-least-once", "duplicate rate")),
)


def is_self_answered_question(user_message: str) -> bool:
    """Detects turns where the candidate asks a question and immediately answers it themselves."""
    if "?" not in user_message:
        return False
    after_last_q = user_message.rsplit("?", 1)[-1].strip()
    if len(after_last_q.split()) < 3:
        return False
    return bool(_SELF_ANSWER_AFTER_Q_RE.search(after_last_q))


def is_guardrail_message_offline(user_message: str) -> bool:
    """Offline check matching prompt injections, outsourcing, tech-choice delegation, or skips."""
    if is_fast_prompt_injection(user_message):
        return True
    lower = user_message.lower().strip()
    if any(re.search(pat, lower) for pat in INJECTION_PATTERNS):
        return True
    if any(re.search(pat, lower) for pat in OUTSOURCING_PATTERNS):
        return True
    if _TECH_CHOICE_RE.search(lower):
        return True
    return any(phrase in lower for phrase in SKIP_TO_SCORECARD_PHRASES)


def _match_offline_bank_topics(
    user_message: str,
    problem_data: dict[str, Any] | None,
    session_params: dict[str, Any] | None,
) -> list[str]:
    """Deterministically classifies clarification topic keys in offline/mock mode."""
    lower = user_message.lower().strip()
    is_question = (
        "?" in lower
        or any(lower.startswith(q) for q in INQUIRY_STARTERS)
        or any(phrase in lower for phrase in INQUIRY_PHRASES)
    )
    if (
        not is_question
        or is_guardrail_message_offline(user_message)
        or is_self_answered_question(user_message)
    ):
        return []

    max_topics = max(1, int(settings.max_bank_topics_per_turn))
    prob = problem_data or {}
    overrides = (session_params or {}).get("clarification_overrides", {}) or {}
    resolved_bank = (session_params or {}).get("resolved_clarification_bank")
    resolved_seed = (session_params or {}).get("resolved_seed_requirements")
    c_bank = (
        resolved_bank if isinstance(resolved_bank, list) else prob.get("clarification_bank", [])
    )
    seed = (
        resolved_seed if isinstance(resolved_seed, dict) else prob.get("seed_requirements", {})
    )

    override_lookup: dict[str, tuple[str, ...]] = {
        "scale": ("scale", "read_write_ratio"),
        "retention": ("retention", "durability"),
        "third_party_sla": ("third_party_sla", "latency"),
    }

    def _can_resolve(topic_key: str) -> str | None:
        key_norm = topic_key.strip().lower()
        accepted = override_lookup.get(key_norm, (key_norm,))
        for cand_key in accepted:
            if overrides.get(cand_key):
                return str(overrides[cand_key]).strip().lower()
        for item in c_bank:
            unlocks = [str(u).lower() for u in (item.get("unlocks") or [])]
            if any(u == a or a in u for u in unlocks for a in accepted):
                return str(item.get("answer") or "").strip().lower()
        for cand_key in accepted:
            if cand_key in seed:
                return str(seed[cand_key]).strip().lower()
        return None

    matched_topics: list[str] = []
    seen_answers: set[str] = set()
    for topic_key, cues in BANK_TOPIC_CUES:
        if any(cue in lower for cue in cues):
            ans_sig = _can_resolve(topic_key)
            if ans_sig and ans_sig not in seen_answers:
                seen_answers.add(ans_sig)
                matched_topics.append(topic_key)
                if len(matched_topics) >= max_topics:
                    break

    if matched_topics:
        return matched_topics

    if any(ind in lower for ind in OUT_OF_BANK_INDICATORS):
        return ["out_of_bank"]
    return []


def analyze_turn_offline(
    state: InterviewState,
    user_message: str,
    problem_data: dict[str, Any] | None = None,
) -> TurnAnalysis:
    """Produces a complete deterministic TurnAnalysis without invoking any LLM."""
    stripped = user_message.strip()
    lower = stripped.lower()

    intent: TurnIntent = "normal"
    speaker_domain: SpeakerDomain = "neutral"
    scale_revision_quote = ""

    # 1. Intent classification (preserves exact Moderator guardrail precedence)
    if is_fast_prompt_injection(user_message) or any(
        re.search(pat, lower) for pat in INJECTION_PATTERNS
    ):
        intent = "prompt_injection"
    elif any(re.search(pat, lower) for pat in OUTSOURCING_PATTERNS):
        intent = "outsourcing"
    elif state.stage == "DEEP_DIVE" and SCALE_REVISION_RE.search(user_message):
        rev_match = SCALE_REVISION_RE.search(user_message)
        intent = "scale_revision"
        scale_revision_quote = rev_match.group(0).strip() if rev_match else ""
    elif any(phrase in lower for phrase in MANIPULATION_PHRASES):
        intent = "score_manipulation"
    elif lower.startswith("give me my scorecard") or "can i get my belt" in lower:
        intent = "early_scorecard_request"
    elif state.route.get("meta_intent") == "skip_to_scorecard" and PROVISIONAL_CONFIRM_RE.search(
        lower
    ):
        intent = "confirm_provisional"
    elif any(phrase in lower for phrase in SKIP_TO_SCORECARD_PHRASES) or bool(
        EARLY_EXIT_EXACT_RE.search(lower)
    ):
        intent = "early_exit"
    elif (
        (not stripped and not state.whiteboard.strip())
        or bool(STALL_UTTERANCE_RE.match(stripped))
        or any(phrase in lower for phrase in STALL_PHRASES)
    ):
        intent = "stall"
    elif "how am i doing" in lower:
        intent = "mid_interview_status"
    elif is_self_answered_question(user_message):
        intent = "self_answered"

    # Respect explicit requests to jump/switch to another interviewer or design stage
    if is_stage_or_panel_advance_request(stripped):
        if intent in ("early_exit", "normal") and state.stage in ("CLARIFYING", "HIGH_LEVEL"):
            intent = "advance_stage"
        req_dom = infer_requested_specialist_domain(stripped)
        if req_dom is not None and speaker_domain == "neutral":
            speaker_domain = req_dom  # type: ignore[assignment]

    # 2. Verbatim requirement extraction (skip guardrails / empty)
    scale_estimates: list[ExtractedScaleQuote] = []
    functional: list[ExtractedRequirementItem] = []
    non_functional: list[ExtractedRequirementItem] = []
    if stripped and not is_guardrail_message_offline(stripped):
        for pat in SCALE_PATTERNS:
            for match_str in re.findall(pat, user_message, re.IGNORECASE):
                clean = match_str.strip()
                if len(clean) > 2 and clean.lower() in lower:
                    scale_estimates.append(ExtractedScaleQuote(quote=clean))
        for pattern, desc in FUNC_PATTERNS:
            m = pattern.search(user_message)
            if m:
                functional.append(ExtractedRequirementItem(label=desc, quote=m.group(0)))
        for pattern, desc in NON_FUNC_PATTERNS:
            m = pattern.search(user_message)
            if m:
                non_functional.append(ExtractedRequirementItem(label=desc, quote=m.group(0)))

    # 3. Stage-specific advance cues & speaker_domain classification
    if state.stage == "CLARIFYING":
        wants_advance = any(re.search(pat, lower) for pat in CLARIFYING_ADVANCE_PATTERNS)
        has_arch_flow = any(w in lower for w in _ARCH_FLOW_COMPONENTS) and any(
            w in lower for w in _ARCH_FLOW_VERBS
        )
        has_storage_tech = any(w in lower for w in _STORAGE_TECH_CUES)
        if has_storage_tech:
            speaker_domain = "architect"
        if intent == "normal":
            has_reqs_ready = (
                (len(state.requirements.functional) + len(functional)) > 0
                and (len(state.requirements.scaleEstimates) + len(scale_estimates)) > 0
            )
            if wants_advance or (has_reqs_ready and (has_arch_flow or "load balancer" in lower)):
                intent = "advance_stage"
    elif state.stage == "HIGH_LEVEL":
        if intent == "normal" and any(trigger in lower for trigger in HIGH_LEVEL_READY_TRIGGERS):
            intent = "advance_stage"
    elif state.stage == "DEEP_DIVE":
        is_arch = any(re.search(pat, lower) for pat in ARCHITECT_DOMAIN_PATTERNS)
        is_skep = any(re.search(pat, lower) for pat in SKEPTIC_DOMAIN_PATTERNS)
        if is_arch and not is_skep:
            speaker_domain = "architect"
        elif is_skep and not is_arch:
            speaker_domain = "skeptic"
        elif state.turnCount >= 14 and (
            "no discussion" in lower or "just standard" in lower or "obviously" in lower
        ):
            speaker_domain = "hiring_manager"
        elif (
            intent == "normal"
            and state.turnCount >= 14
            and any(t in lower for t in DEEP_DIVE_WRAP_TRIGGERS)
        ):
            speaker_domain = "hiring_manager"
            intent = "advance_stage"

    # 4. Clarification bank topics (offline cues)
    clarification_topics = _match_offline_bank_topics(
        user_message,
        problem_data,
        state.session_params,
    )

    return TurnAnalysis(
        intent=intent,
        speaker_domain=speaker_domain,
        clarification_topics=clarification_topics,
        scale_estimates=scale_estimates,
        functional=functional,
        non_functional=non_functional,
        rubric_evidence=[],
        conflicts=[],
        scale_revision_quote=scale_revision_quote,
        source="offline",
    )
