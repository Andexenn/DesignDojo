from __future__ import annotations

from designdojo.models.state import EvidenceItem, InterviewState
from designdojo.tools.hiring_tools import verify_quote


class EvidenceRecorderWorker:
    """Silent worker node that records candidate design assertions and trade-offs."""

    RUBRIC_CLUES = [
        (
            "requirements_gathering",
            ["dau", "qps", "read-to-write", "urls/month", "latency <", "durability"],
        ),
        (
            "data_modeling",
            [
                "partition key",
                "primary key",
                "postgres",
                "redis",
                "dynamodb",
                "cassandra",
                "sharding",
                "schema",
            ],
        ),
        (
            "scalability_reasoning",
            [
                "outage",
                "circuit breaker",
                "stampede",
                "failover",
                "cache eviction",
                "lru",
                "replication",
            ],
        ),
        (
            "trade_off_articulation",
            [
                "we trade",
                "trade-off",
                "instead of",
                "compromise",
                "gain",
                "sacrifice",
                "better than",
            ],
        ),
    ]

    def process(self, state: InterviewState, user_message: str) -> InterviewState:
        lower = user_message.lower().strip()
        if len(lower) < 15:
            return state

        # Guard against unarticulated assertions (DEV-004 evidence hygiene)
        unarticulated_markers = ["no discussion needed", "just standard", "obviously"]
        if any(marker in lower for marker in unarticulated_markers):
            return state

        current_turn = state.turnCount

        for rubric, keywords in self.RUBRIC_CLUES:
            for kw in keywords:
                if kw in lower:
                    # Extract sentence or snippet containing keyword
                    snippet = self._extract_snippet(user_message, kw)
                    if snippet and verify_quote(snippet, state.messages):
                        # Avoid duplicates
                        existing_quotes = [e.quote.lower() for e in state.scorecardDraft.evidence]
                        if snippet.lower() not in existing_quotes:
                            state.scorecardDraft.evidence.append(
                                EvidenceItem(
                                    rubric=rubric,
                                    quote=snippet[:90],
                                    turn=current_turn,
                                )
                            )
                    break
        return state

    def _extract_snippet(self, full_text: str, keyword: str) -> str:
        sentences = full_text.split(".")
        for s in sentences:
            if keyword in s.lower():
                return s.strip()
        return full_text[:90].strip()
