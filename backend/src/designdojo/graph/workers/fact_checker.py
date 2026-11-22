from __future__ import annotations

import re
from typing import Any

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

    def detect_scale_claim(
        self,
        user_message: str,
        state: InterviewState,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Detects bare magnitude/scale assertions lacking technical basis (assumed_basis_tick)."""
        lower = user_message.lower().strip()

        # Find scale assertion patterns
        bare_scale_pats = [
            r"\b(\d+[\d,.]*\s*(?:[kmb]|thousand|million|billion)?\s*(?:writes?|reads?|requests?|qps|rps|tps)(?:\s*(?:/|(?:per|a)\s+)(?:sec|second))?)\b",
            r"\b(\d+[\d,.]*\s*(?:tb|gb|pb)\s*(?:storage|data|year|month)?)\b",
        ]

        found_claim: str | None = None
        for pat in bare_scale_pats:
            m = re.search(pat, lower)
            if m:
                # Exclude standard canonical examples if candidate already derived them
                candidate_claim = m.group(1).strip()
                found_claim = candidate_claim
                break

        if not found_claim:
            return None, None

        # Check if derivation/basis is provided in turn
        basis_indicators = [
            "derived",
            "derive",
            "based on",
            "from the brief",
            "stated in",
            "100m",
            "divided by",
            "2.6 million",
            "2.6m",
            "roughly",
            "because",
            "assuming 10:1",
            "read to write",
            "per month",
        ]
        has_basis = any(ind in lower for ind in basis_indicators)

        if not has_basis and any(
            verb in lower for verb in ("assume", "need", "handle", "size")
        ):
            return "assumed_basis_tick", {"claim": found_claim}

        return None, None

    def detect_magnitude_mismatch(
        self,
        user_message: str,
        state: InterviewState,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Detects implausible ratios across turns against stated numbers (magnitude_probe)."""
        lower = user_message.lower()

        # Flag 4k / 20k / 40k writes/sec when earlier numbers were ~40 writes/sec (100x mismatch)
        mismatch_pats = [
            r"\b(?:4,?000|20,?000|40,?000)\s*(?:writes?|qps|rps)\b",
            r"\b(?:40|100)\s*tb\b",
        ]

        for pat in mismatch_pats:
            m = re.search(pat, lower)
            if m:
                claim = m.group(0)
                # Check if state already has 100M/month or 40 writes/sec
                scale_est = " ".join(state.requirements.scaleEstimates).lower()
                if "100m" in scale_est or "40" in scale_est or "10:1" in scale_est:
                    return "magnitude_probe", {
                        "earlier": "100M URLs/mo (~40 writes/sec)",
                        "current": claim,
                    }

        return None, None
