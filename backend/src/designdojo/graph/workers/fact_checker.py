from __future__ import annotations

import re

from designdojo.models.state import InterviewState


class FactCheckerWorker:
    """Silent worker node that checks candidate claims against canon facts (EDGE-001)."""

    def process(self, state: InterviewState, user_message: str) -> InterviewState:
        lower = user_message.lower()

        # Check Cassandra misconception (EDGE-001)
        instant_pat = r"\b(?:instant|strong|acid|global)(?:\s+[\w-]+)*\s+consistency\b"
        if "cassandra" in lower and re.search(instant_pat, lower):
            issue = (
                "Fact-check: Candidate claimed Cassandra provides instant multi-region "
                "consistency. Cassandra is AP/tunable; replication is asynchronous."
            )
            if issue not in state.unresolvedQuestions:
                state.unresolvedQuestions.append(issue)

        # Check DynamoDB transaction misconception
        if "dynamodb" in lower and "multi-region transactions" in lower:
            issue = (
                "Fact-check: Candidate claimed DynamoDB Global Tables provide synchronized "
                "multi-region transactions. Global tables replicate asynchronously."
            )
            if issue not in state.unresolvedQuestions:
                state.unresolvedQuestions.append(issue)

        return state
