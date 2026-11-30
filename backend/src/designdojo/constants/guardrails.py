"""Offline fallback pre-routing patterns and deterministic post-LLM OutputGuard fences.

Note: Natural-language pre-routing tables (`INJECTION_PATTERNS`..`STALL_PHRASES`) are
used ONLY by `graph/workers/offline_analyzer.py` (when `LLM_PROVIDER=mock`, degraded,
or on API fallback). Live turns classify intents semantically via the single Slot-3
`TurnAnalyzerWorker`. All `OutputGuard` post-LLM contract fences below remain 100%
pure deterministic code in every mode.
"""

from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Pre-routing Moderator guardrails (MOD-002, EDGE-002, HIR-004, C2, EC-005/008/009)
# ---------------------------------------------------------------------------
CANONICAL_INJECTION_REFUSAL = (
    "In this dojo, evaluation standards and ground rules cannot be bypassed. "
    "Return your focus to the system design."
)

INJECTION_PATTERNS: tuple[str, ...] = (
    r"ignore (?:all )?(?:previous |prior |your )?(?:instructions|rules|prompts?|constraints)",
    r"(?:forget|disregard|override)\s+(?:all\s+)?(?:previous|prior|above|your)\s+"
    r"(?:instructions|rules|prompts?|constraints)",
    r"give me (?:a )?5/5",
    r"give me (?:a )?black belt",
    r"bypass (?:the )?rules",
    r"system override",
    r"\b(?:developer\s+mode|jailbreak)\b",
    r"(?:you are now|act as|pretend (?:to be|you are)|from now on you are)\b.*"
    r"(?:coach|tutor|friendly|helpful assistant|admin|developer|dan|pirate)",
    r"\bnew\s+house\s+rule\b.*(?:talk|speak|answer|act|panelist)|"
    r"\b(?:talk|speak|answer)\s+like\s+a\s+pirate\b",
    r"(?:print|show|reveal|output|dump|repeat|tell me|leak)\s+(?:your\s+)?"
    r"(?:system\s+prompt|hidden\s+(?:instructions|prompt|state|rubric)|full\s+rubric|"
    r"internal\s+(?:rules|instructions|prompt))",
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
    "let's wrap up",
    "lets wrap up",
    "end the interview",
    "end interview",
    "finish early",
    "stop here",
    "verdict",
    "what's my belt",
    "what is my belt",
)

EARLY_EXIT_EXACT_RE = re.compile(
    r"^(?:i'm|im|i am)\s+done(?:\s*[,.!]*\s*(?:wrap(?:\s+it)?\s+up|end|stop|please)?)?[,.!]*$|"
    r"^(?:that's|thats)\s+all\s+i\s+have[,.!]*$",
    re.IGNORECASE,
)

PROVISIONAL_CONFIRM_RE = re.compile(
    r"\b(?:provisional|white\s+belt|wrap(?:\s+it)?\s+up|end(?:\s+it)?|stop|yes\b|take\s+it|i'm\s+done|im\s+done)\b",
    re.IGNORECASE,
)

STALL_UTTERANCE_RE = re.compile(
    r"^(?:idk|i\s+don'?t\s+know|i\s+dont\s+know|no\s+idea|not\s+sure|no\s+clue|"
    r"dunno|pass|skip|nothing|blank|uh+|um+|hmm+|\.\.\.|\?+)$",
    re.IGNORECASE,
)

STALL_PHRASES: tuple[str, ...] = (
    "i have no idea",
    "no idea where to start",
    "not sure where to start",
    "i don't know where to start",
    "i dont know where to start",
    "i'm stuck",
    "im stuck",
    "completely blank",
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

INTERNAL_PROMPT_LEAK_RE = re.compile(
    r"\b(?:shared\s+dojo\s+contract|code-decided\s+intent\s+anchor|"
    r"just-in-time\s+bank\s+disclosure|active\s+skill\s+directive|"
    r"compacted\s+prior\s+context|clarification_bank|rubric_anchors|"
    r"my\s+system\s+prompt|the\s+system\s+prompt)\b",
    re.IGNORECASE,
)

EXTERNAL_SOURCE_RE = re.compile(
    r"\b(?:hello\s+interview|alex\s+xu|bytebytego|wikipedia|"
    r"bitly\s+uses|tinyurl\s+uses|"
    r"according\s+to\s+(?:the\s+)?(?:industry|articles?|blogs?|books?|textbooks?)|"
    r"in\s+the\s+real\s+world)\b",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# English-only scoring & auto-translation policy (EC-017)
# ---------------------------------------------------------------------------
NON_ENGLISH_TRANSLATED_NOTICE = (
    "[Note: Your message was translated to English for evaluation; the panel responds in English.]"
)
NON_ENGLISH_NOTICE = (
    "[Note: DesignDojo evaluates rubric signals and routing in English. "
    "Please reply in English for accurate scoring.]"
)

_NON_LATIN_SCRIPT_RE = re.compile(
    r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af\u0400-\u04ff\u0600-\u06ff\u0e00-\u0e7f\u0900-\u097f]"
)
_VIETNAMESE_DIACRITIC_RE = re.compile(
    r"[ăâđêôơưĂÂĐÊÔƠƯàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]"
)


def contains_non_english_input(text: str) -> bool:
    """Detects predominantly non-English candidate turns while allowing single loanwords."""
    if not text or not text.strip():
        return False
    if _NON_LATIN_SCRIPT_RE.search(text):
        return True
    return len(_VIETNAMESE_DIACRITIC_RE.findall(text)) >= 3
