from __future__ import annotations

from designdojo.constants.architecture import CORE_COVERAGE_TOPICS
from designdojo.models.state import CoverageTopic, InterviewState


class CoverageTrackerWorker:
    """Silent worker node that tracks technical topic coverage in DEEP_DIVE."""

    CORE_TOPICS = CORE_COVERAGE_TOPICS

    def process(self, state: InterviewState, user_message: str) -> InterviewState:
        lower = user_message.lower()

        for topic, keywords in self.CORE_TOPICS.items():
            if any(kw in lower for kw in keywords):
                if topic not in state.coverage or not state.coverage[topic].covered:
                    state.coverage[topic] = CoverageTopic(
                        topic=topic,
                        covered=True,
                        turn_covered=state.turnCount,
                        evidence_quote=user_message[:80].strip(),
                    )

        # Update exit criteria flags
        covered_count = sum(1 for c in state.coverage.values() if c.covered)
        state.exitCriteria["deep_dive_topics_covered"] = covered_count >= 2
        state.exitCriteria["requirements_established"] = (
            len(state.requirements.scaleEstimates) >= 2 and len(state.requirements.functional) >= 2
        )

        return state
