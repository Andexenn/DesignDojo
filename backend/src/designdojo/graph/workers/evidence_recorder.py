from __future__ import annotations

import re

from designdojo.constants.extraction import RUBRIC_CLUES, UNARTICULATED_MARKERS
from designdojo.models.analysis import TurnAnalysis
from designdojo.models.state import EvidenceItem, InterviewState
from designdojo.tools.hiring_tools import verify_quote

# Split sentences without slicing through decimals like 99.99% or ~3.5T
SENTENCE_SPLIT_RE = re.compile(r"(?<!\d)\.(?!\d)\s*|\n+")

_BUZZWORD_FILLER = {
    "cost",
    "latency",
    "trade",
    "tradeoff",
    "tradeoffs",
    "trade-off",
    "trade-offs",
    "lose",
    "gain",
    "instead",
    "vs",
    "versus",
    "over",
    "acid",
    "qps",
    "dau",
    "shard",
    "sharding",
    "cache",
    "caching",
    "replication",
    "consistency",
    "durability",
    "availability",
    "partition",
    "and",
    "or",
    "the",
    "a",
    "an",
    "to",
    "for",
    "of",
    "in",
    "on",
    "with",
    "is",
    "are",
    "be",
}


def _is_substantive_snippet(snippet: str) -> bool:
    """Rejects pure buzzword-list stuffing lacking explanatory structure (EC-015)."""
    words = [w.lower() for w in re.findall(r"[a-zA-Z0-9-]+", snippet)]
    if len(words) < 5:
        return False
    non_filler = {w for w in words if w not in _BUZZWORD_FILLER and len(w) >= 2}
    return len(non_filler) >= 3


class EvidenceRecorderWorker:
    """Silent worker node that records candidate design assertions and trade-offs."""

    RUBRIC_CLUES = RUBRIC_CLUES

    def process(
        self,
        state: InterviewState,
        user_message: str,
        turn_analysis: TurnAnalysis | None = None,
    ) -> InterviewState:
        lower = user_message.lower().strip()
        if len(lower) < 15:
            return state

        # Guard against unarticulated assertions (DEV-004 evidence hygiene)
        if any(marker in lower for marker in UNARTICULATED_MARKERS):
            return state

        current_turn = state.turnCount
        existing_quotes = {e.quote.lower() for e in state.scorecardDraft.evidence}

        # Phase 4 (live mode): ingest semantic rubric evidence ONLY after pure-code verification
        if turn_analysis is not None and turn_analysis.source == "llm":
            for item in turn_analysis.rubric_evidence:
                if item.rubric == "trade_off_articulation" and not item.is_articulated_tradeoff:
                    continue
                snippet = item.quote.strip()[:120].strip()
                if (
                    snippet
                    and snippet.lower() not in existing_quotes
                    and _is_substantive_snippet(snippet)
                    and verify_quote(snippet, state.messages)
                ):
                    state.scorecardDraft.evidence.append(
                        EvidenceItem(
                            rubric=item.rubric,
                            quote=snippet,
                            turn=current_turn,
                        )
                    )
                    existing_quotes.add(snippet.lower())
            return state

        # Offline / mock CI deterministic keyword fallback
        for rubric, keywords in self.RUBRIC_CLUES:
            for kw in keywords:
                if kw in lower:
                    # Extract sentence or snippet containing keyword, trimmed cleanly to 90 chars
                    snippet = self._extract_snippet(user_message, kw)[:90].strip()
                    if (
                        snippet
                        and snippet.lower() not in existing_quotes
                        and _is_substantive_snippet(snippet)
                        and verify_quote(snippet, state.messages)
                    ):
                        state.scorecardDraft.evidence.append(
                            EvidenceItem(
                                rubric=rubric,
                                quote=snippet,
                                turn=current_turn,
                            )
                        )
                        existing_quotes.add(snippet.lower())
                    break
        return state

    def _extract_snippet(self, full_text: str, keyword: str) -> str:
        sentences = [s.strip() for s in SENTENCE_SPLIT_RE.split(full_text) if s.strip()]
        for s in sentences:
            if keyword in s.lower():
                return s
        return full_text[:90].strip()
