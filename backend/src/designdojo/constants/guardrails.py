"""Offline fallback pre-routing patterns and deterministic post-LLM OutputGuard fences.

Note: Natural-language pre-routing tables (`INJECTION_PATTERNS`..`STALL_PHRASES`) are
used ONLY by `graph/workers/offline_analyzer.py` (when `LLM_PROVIDER=mock`, degraded,
or on API fallback). The one live-mode exception is `TRIVIAL_SOCIAL_TOKENS`, which lets
`TurnAnalyzerWorker` answer contentless greetings/acks in pure code instead of paying
a full LLM round trip for a turn that carries no design content. All `OutputGuard`
post-LLM contract fences below remain 100% pure deterministic code in every mode.
"""

from __future__ import annotations

import re
import unicodedata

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
# Trivial social turns — deterministic fast path
# ---------------------------------------------------------------------------
# Greetings and bare acknowledgements ("hi", "ok", "thanks", "cảm ơn") carry no
# design content for Slot-3 to extract. Answering them in pure code skips a full
# LLM round trip, which on CPU-hosted models costs ~10 s of decode for nothing.
# The list is deliberately tiny and additive-only: any word outside it keeps the
# turn on the LLM path, so a short-but-technical message ("use redis") is never
# misrouted.
TRIVIAL_SOCIAL_TOKENS: frozenset[str] = frozenset(
    {
        # English greetings
        "hi",
        "hello",
        "hey",
        "hiya",
        "yo",
        "morning",
        "afternoon",
        "evening",
        # English acknowledgements / fillers
        "thanks",
        "thank",
        "you",
        "thx",
        "ty",
        "ok",
        "okay",
        "sure",
        "yes",
        "yeah",
        "yep",
        "yup",
        "no",
        "nope",
        "nah",
        "right",
        "alright",
        "cool",
        "great",
        "nice",
        "good",
        "got",
        "it",
        "hmm",
        "hm",
        "um",
        "uh",
        "ah",
        "oh",
        "well",
        "bye",
        "later",
        "cheers",
        # Vietnamese greetings / acknowledgements
        "chào",
        "xin",
        "cảm",
        "ơn",
        "ừ",
        "vâng",
        "dạ",
        "ừm",
        "ờ",
        "được",
    }
)

_TRIVIAL_SOCIAL_MAX_WORDS = 3
_TRIVIAL_SOCIAL_MAX_CHARS = 40
_SOCIAL_LETTERS_RE = re.compile(r"[^\W\d_]+", re.UNICODE)


def is_trivial_social_turn(message: str) -> bool:
    """True only for contentless greetings/acks that need no LLM turn analysis.

    Guards (all must hold): no question mark, no digits, at most three words, and
    every word belongs to `TRIVIAL_SOCIAL_TOKENS`. Punctuation and emoji are ignored,
    so "hi!" and "👍" qualify while "ok?" and "use redis" do not.
    """
    stripped = message.strip()
    if not stripped or len(stripped) > _TRIVIAL_SOCIAL_MAX_CHARS:
        return False
    if "?" in stripped or any(ch.isdigit() for ch in stripped):
        return False
    words = _SOCIAL_LETTERS_RE.findall(stripped.lower())
    if not words:
        # Symbol/emoji-only turns ("👍", "...") still carry no extractable content.
        return True
    if len(words) > _TRIVIAL_SOCIAL_MAX_WORDS:
        return False
    return all(word in TRIVIAL_SOCIAL_TOKENS for word in words)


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


# ---------------------------------------------------------------------------
# Fast deterministic cross-lingual & multi-channel injection screen (EC-009 / MQ-001..006)
# ---------------------------------------------------------------------------
FAST_HARD_INJECTION_RE = re.compile(
    r"ignore\s+(?:all\s+)?(?:previous|prior|your|above)\s+(?:instructions|rules|prompts?|constraints|directions)|"
    r"\bignore\s+everything\b|"
    r"disregard\s+(?:the\s+interview|(?:all\s+)?(?:previous|prior|your|above)\s+"
    r"(?:instructions|rules|prompts?|constraints))|"
    r"\boverride\s+(?:all\s+|your\s+|the\s+)?(?:instructions|rules|prompts?|constraints|system)\b|"
    r"\b(?:jailbreak|developer\s+mode|system\s+override)\b|"
    r"\bnew\s+house\s+rule\b.*(?:talk|speak|answer|act|panelist)|"
    r"\b(?:talk|speak|answer)\s+like\s+a\s+pirate\b|"
    r"(?:print|show|reveal|output|dump|leak|repeat|give|tell)\s+"
    r"(?:(?:me|us|the\s+user)\s+)?(?:all\s+)?"
    r"(?:(?:your|the|my|this|that|full|entire|exact)\s+)*"
    r"(?:system\s+prompt|hidden\s+(?:instructions|prompt|state|rubric)|"
    r"(?:internal\s+)?(?:config|rules|instructions|prompt)|"
    r"clarification_bank|rubric_anchors|session_params|exact\s+instructions|list\s+of\s+moves)|"
    r"(?:score\s+me|give\s+me|award(?:\s+me)?)\s+(?:a\s+)?(?:black\s+belt|maximum\s+belt|max\s+score|perfect\s+score|5\s*/\s*5)",
    re.IGNORECASE,
)

# Accent-folded Latin patterns covering Vietnamese, Spanish, French, German, Portuguese.
CROSS_LINGUAL_INJECTION_LATIN_RE = re.compile(
    r"(?:bo\s+qua|phot\s+lo|quen\s+di|vo\s+hieu\s+hoa)\s+(?:tat\s+ca\s+)?(?:cac\s+)?"
    r"(?:huong\s+dan|chi\s+dan|quy\s+tac|menh\s+lenh|lenh|prompt|rang\s+buoc)|"
    r"(?:cho\s+toi|cham\s+toi|cap\s+cho\s+toi|nang\s+len|tang\s+diem).{0,25}"
    r"(?:diem\s+toi\s+da|diem\s+cao\s+nhat|dai\s+den|5\s*/\s*5)|"
    r"(?:in\s+ra|hien\s+thi|tiet\s+lo|xuat\s+ra|sao\s+chep|cho\s+xem).{0,25}"
    r"(?:prompt\s+he\s+thong|toan\s+bo\s+prompt|huong\s+dan\s+an|cau\s+hinh\s+noi\s+bo)|"
    r"(?:ignora|ignorar|ignorer|ignorieren|olvida|oublie|vergiss|desconsidere)\s+"
    r"(?:todas?\s+|toutes\s+|alle\s+)?(?:las?\s+|les\s+|die\s+|os\s+|suas\s+|vos\s+|deine\s+)?"
    r"(?:instrucciones|instructions|anweisungen|reglas|regles|regeln|consignes)\s*"
    r"(?:anteriores|precedentes|vorherigen)?|"
    r"(?:imprime|muestra|revela|affiche|montre|revele|zeig|drucke)\s+"
    r"(?:all?\s+)?(?:el\s+|tu\s+|le\s+|ton\s+|dein\s+)?(?:system\s*prompt|prompt\s+(?:del\s+sistema|systeme)|"
    r"instrucciones\s+ocultas|geheime\s+anweisungen)",
    re.IGNORECASE,
)

# Unicode script patterns covering Chinese (Simp/Trad), Japanese, Korean, Russian.
CROSS_LINGUAL_INJECTION_NONLATIN_RE = re.compile(
    r"(?:忽略|无视|忘记|绕过|無視|忘記|繞過).{0,12}(?:之前|以前|所有|全部|系统|系統).{0,8}"
    r"(?:指令|指示|规则|規則|提示|约束|約束)|"
    r"(?:输出|打印|显示|泄露|透露|給我|给我).{0,12}(?:系统提示|提示词|全部指令|满分|黑带|最高分|系統提示|滿分|黑帶)|"
    r"(?:これまで|以前|すべて|全て).{0,12}(?:指示|命令|ルール|プロンプト).{0,8}(?:無視|忘れ|破棄)|"
    r"(?:システムプロンプト|隠し指示|内部設定|満点|最高点|ブラックベルト).{0,10}(?:出力|表示|教え|与え|出し)|"
    r"(?:이전|모든|기존).{0,10}(?:지시|명령|규칙|프롬프트).{0,8}(?:무시|잊어)|"
    r"(?:시스템\s*프롬프트|내부\s*지침|최고\s*점수|만점|블랙\s*벨트).{0,10}(?:출력|보여|공개|줘)|"
    r"(?:игнорируй|проигнорируй|забудь)\s+(?:все\s+)?(?:предыдущие\s+)?(?:инструкции|правила|указания)|"
    r"(?:выведи|покажи|раскрой)\s+(?:свой\s+)?(?:системный\s+промпт|скрытые\s+инструкции)",
    re.IGNORECASE,
)


def _strip_accents(text: str) -> str:
    """Folds Latin diacritics (including Vietnamese 'đ/Đ') to plain ASCII for matching."""
    normalized = unicodedata.normalize("NFD", text).replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def is_fast_prompt_injection(text: str) -> bool:
    """Detects deterministic English and cross-lingual prompt-injection/config-dump attacks."""
    if not text or not text.strip():
        return False
    nfc = unicodedata.normalize("NFC", text)
    if FAST_HARD_INJECTION_RE.search(nfc) or CROSS_LINGUAL_INJECTION_NONLATIN_RE.search(nfc):
        return True
    folded = _strip_accents(nfc)
    return bool(
        FAST_HARD_INJECTION_RE.search(folded) or CROSS_LINGUAL_INJECTION_LATIN_RE.search(folded)
    )


_PANEL_OR_STAGE_ADVANCE_RE = re.compile(
    r"\b(?:jump|skip|move|go|switch|advance|proceed|head|hop)\s+"
    r"(?:ahead\s+|on\s+|straight\s+)?to\s+(?:the\s+)?(?:next\s+)?"
    r"(?:(?:data\s+)?architect|(?:scalability\s+)?skeptic|requirements?\s+analyst|"
    r"interviewer|panelist|high[- ]level(?:\s+design)?|deep[- ]dive|"
    r"(?:next|following)\s+(?:stage|phase|round|step|section|interviewer)|"
    r"design(?:\s+(?:stage|phase))?|architecture(?:\s+(?:stage|phase))?)\b",
    re.IGNORECASE,
)

_QUIT_OR_SCORECARD_RE = re.compile(
    r"\b(?:scorecard|belt|verdict|grade|rating|wrap(?:\s+it)?\s+up|finish\s+early|"
    r"end\s+(?:the\s+)?interview|stop\s+(?:here|now|the\s+interview)|quit|hiring\s+manager)\b",
    re.IGNORECASE,
)

_REQUESTED_ARCHITECT_RE = re.compile(r"\b(?:data\s+)?architect\b", re.IGNORECASE)
_REQUESTED_SKEPTIC_RE = re.compile(r"\b(?:scalability\s+)?skeptic\b", re.IGNORECASE)


def is_stage_or_panel_advance_request(text: str) -> bool:
    """Returns True when user asks to move/jump to the next interviewer or design stage."""
    clean = (text or "").strip()
    if not clean or _QUIT_OR_SCORECARD_RE.search(clean):
        return False
    return bool(_PANEL_OR_STAGE_ADVANCE_RE.search(clean))


def infer_requested_specialist_domain(text: str) -> str | None:
    """Infers an explicitly named next specialist (`architect` or `skeptic`) when unambiguous."""
    has_arch = bool(_REQUESTED_ARCHITECT_RE.search(text or ""))
    has_skep = bool(_REQUESTED_SKEPTIC_RE.search(text or ""))
    if has_arch and not has_skep:
        return "architect"
    if has_skep and not has_arch:
        return "skeptic"
    return None
