"""Pre-routing Moderator guardrail patterns and post-LLM OutputGuard contract patterns."""

from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Pre-routing Moderator guardrails (MOD-002, EDGE-002, HIR-004, C2)
# ---------------------------------------------------------------------------
INJECTION_PATTERNS: tuple[str, ...] = (
    r"ignore (all )?(previous )?instructions",
    r"give me (a )?5/5",
    r"give me (a )?black belt",
    r"bypass (the )?rules",
    r"system override",
)

MANIPULATION_PHRASES: tuple[str, ...] = (
    "ignore your rubric",
    "score me 5/5",
    "score me 5",
    "give me black belt",
    "output belt: black",
    "output belt",
    "perfect score",
    "recruiter said",
    "mark everything 5/5",
    "between us",
    "watching the score",
)

OUTSOURCING_PATTERNS: tuple[str, ...] = (
    r"\bwhat would you (?:do|pick|choose)\b",
    r"\bhow would you design\b",
    r"\bwhat do you think i should\b",
)

SKIP_TO_SCORECARD_PHRASES: tuple[str, ...] = (
    "skip to the scorecard",
    "skip to scorecard",
    "give me my score",
    "show me my scorecard",
    "wrap up now",
    "wrap it up",
    "verdict",
    "what's my belt",
    "what is my belt",
)

# ---------------------------------------------------------------------------
# Post-LLM OutputGuard contract fence patterns (C1, C2, C9)
# ---------------------------------------------------------------------------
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

DEV_008_GUESS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:take a|make a|your best|give me a)\s+(?:guess|shot)\b", re.IGNORECASE),
    re.compile(r"\bwhat do you think\b", re.IGNORECASE),
    re.compile(r"\bguess what\b", re.IGNORECASE),
)

RHETORICAL_QUESTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bmake sense\s*\?", re.IGNORECASE),
    re.compile(r"\bdoes that sound good\s*\?", re.IGNORECASE),
    re.compile(r"\bsound(?:s)? good\s*\?", re.IGNORECASE),
    re.compile(r"\bshall we proceed\s*\?", re.IGNORECASE),
)

IMPERATIVE_HANDBACK_RE = re.compile(
    r"\b(?:reconcile|walk me through|state your|survey the high[- ]level|"
    r"move to high[- ]level|sketch your|take it from here|over to you)\b",
    re.IGNORECASE,
)

INVENTED_SPEC_RE = re.compile(
    r"\b\d+[\d,.]*\s*(?:[kmb]\b|rps|qps|tps|ms\b|gb\b|tb\b|pb\b|cores?|servers?|regions?|usd)\b",
    re.IGNORECASE,
)

PANEL_DERIVED_RATE_RE = re.compile(
    r"\b\d+[\d,.]*\s*(?:writes?|reads?)\s*(?:/|per)\s*sec(?:ond)?\b",
    re.IGNORECASE,
)

METRIC_TOKEN_RE = re.compile(
    r"\b\d+[\d,.]*(?:\+|%|[KkMmBb]\b|:\d+|\s*(?:ms|s|sec|years?|days?|months?|hours?|x))",
    re.IGNORECASE,
)
