from __future__ import annotations

import re

from designdojo.constants.extraction import RUBRIC_CLUES, UNARTICULATED_MARKERS
from designdojo.models.state import EvidenceItem, InterviewState
from designdojo.tools.hiring_tools import verify_quote

# Split sentences without slicing through decimals like 99.99% or ~3.5T
SENTENCE_SPLIT_RE = re.compile(r"(?<!\d)\.(?!\d)\s*|\n+")


class EvidenceRecorderWorker:
    """Silent worker node that records candidate design assertions and trade-offs."""

    RUBRIC_CLUES = RUBRIC_CLUES

    def process(self, state: InterviewState, user_message: str) -> InterviewState:
        lower = user_message.lower().strip()
        if len(lower) < 15:
            return state

        # Guard against unarticulated assertions (DEV-004 evidence hygiene)
        if any(marker in lower for marker in UNARTICULATED_MARKERS):
            return state

        current_turn = state.turnCount

        for rubric, keywords in self.RUBRIC_CLUES:
            for kw in keywords:
                if kw in lower:
                    # Extract sentence or snippet containing keyword, trimmed cleanly to 90 chars
                    snippet = self._extract_snippet(user_message, kw)[:90].strip()
                    if snippet and verify_quote(snippet, state.messages):
                        existing_quotes = [e.quote.lower() for e in state.scorecardDraft.evidence]
                        if snippet.lower() not in existing_quotes:
                            state.scorecardDraft.evidence.append(
                                EvidenceItem(
                                    rubric=rubric,
                                    quote=snippet,
                                    turn=current_turn,
                                )
                            )
                    break
        return state

    def _extract_snippet(self, full_text: str, keyword: str) -> str:
        sentences = [s.strip() for s in SENTENCE_SPLIT_RE.split(full_text) if s.strip()]
        for s in sentences:
            if keyword in s.lower():
                return s
        return full_text[:90].strip()
