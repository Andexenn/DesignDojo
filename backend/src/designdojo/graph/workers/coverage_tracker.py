from __future__ import annotations

import re

from designdojo.constants.architecture import CORE_COVERAGE_TOPICS
from designdojo.models.state import CoverageTopic, InterviewState

# A turn only counts as evidence when it *asserts* a decision. Questions, requests
# and meta prompts name topics but prove nothing ("can we cache fees?").
_QUESTION_OR_REQUEST_RE = re.compile(
    r"^(?:what|how|why|when|where|who|which|can|could|should|would|will|do|does|did|"
    r"is|are|am|was|were|may|might|shall|have|has|any|tell|explain|describe|show|"
    r"walk\s+me|what\s+about|how\s+about)\b",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_SPLIT_RE.split(text.strip()) if part.strip()]


def _is_assertion(sentence: str) -> bool:
    clean = sentence.strip()
    if not clean or clean.endswith("?"):
        return False
    return not _QUESTION_OR_REQUEST_RE.match(clean)


def _evidence_sentence(text: str, keywords: tuple[str, ...]) -> str:
    """Returns the first sentence that mentions a topic *and* asserts something."""
    for sentence in _sentences(text):
        lower = sentence.lower()
        if any(keyword in lower for keyword in keywords) and _is_assertion(sentence):
            return sentence
    return ""


class CoverageTrackerWorker:
    """Silent worker node that tracks technical topic coverage in DEEP_DIVE."""

    CORE_TOPICS = CORE_COVERAGE_TOPICS

    def process(
        self,
        state: InterviewState,
        user_message: str,
        *,
        intent: str | None = None,
    ) -> InterviewState:
        # Deep-dive coverage is evidence for the scorecard; a CLARIFYING question
        # must never be banked as a covered trade-off.
        if state.stage != "DEEP_DIVE":
            return state
        if intent in ("prompt_injection", "score_manipulation", "outsourcing", "early_exit"):
            return state

        for topic, keywords in self.CORE_TOPICS.items():
            evidence = _evidence_sentence(user_message, keywords)
            if not evidence:
                continue
            if topic not in state.coverage or not state.coverage[topic].covered:
                state.coverage[topic] = CoverageTopic(
                    topic=topic,
                    covered=True,
                    turn_covered=state.turnCount,
                    evidence_quote=evidence,
                )

        # Update exit criteria flags
        covered_count = sum(1 for c in state.coverage.values() if c.covered)
        state.exitCriteria["deep_dive_topics_covered"] = covered_count >= 2
        state.exitCriteria["requirements_established"] = (
            len(state.requirements.scaleEstimates) >= 2
            and len(state.requirements.functional) >= 2
        )

        return state
