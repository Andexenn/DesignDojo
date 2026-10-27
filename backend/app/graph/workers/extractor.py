from __future__ import annotations

import re

from app.models.state import InterviewState


class RequirementsExtractorWorker:
    """Silent worker node that extracts quantitative constraints and requirements.

    Requires that every recorded scale estimate corresponds to a substring
    actually uttered by the candidate (HIR-002 compliance).
    """

    SCALE_PATTERNS = [
        (
            r"\b\d+[\d,.]*\s*(?:[KkMmBb]|million|billion|thousand)?\s*"
            r"(?:(?:new|active|total|shortened|incoming|unique)\s+)?"
            r"(?:DAU|MAU|users?|requests?|posts?|URLs?|notifications?|events?|messages?|writes?|reads?|queries?)"
            r"(?:\s*(?:/|(?:per|a)\s+)(?:sec|second|day|month|year|hr|hour))?\b"
        ),
        (
            r"\b\d+\s*(?::|to)\s*\d+\s*"
            r"(?:read[- ]to[- ]write|write[- ]to[- ]read|read/write|ratio)?\b"
        ),
        r"\b\d+[\d,.]*\s*(?:qps|rps|tps)\b",
        (
            r"\b(?:latency|p99|p95|p50|response time)\s*"
            r"(?:<|<=|under|around|~)?\s*\d+\s*(?:ms|s|seconds?)\b"
        ),
        r"\b\d+\s*(?:ms|s|seconds?)\s*(?:latency|p99|p95|response time)\b",
        r"\b\d+\s*(?:days?|months?|years?)\s*(?:retention|durability|storage)?\b",
    ]

    FUNC_PATTERNS = [
        (re.compile(r"\bshorten(?:ing|ed|s)?\b", re.IGNORECASE), "URL shortening"),
        (re.compile(r"\bredirect(?:ion|s|ed)?\b", re.IGNORECASE), "URL redirection"),
        (re.compile(r"\b(?:custom\s+)?alias(?:es)?\b", re.IGNORECASE), "Custom alias support"),
        (re.compile(r"\bexpir(?:y|ation|e|es|ed)\b", re.IGNORECASE), "Link expiration"),
        (
            re.compile(r"\banalytics|metrics|click\s+tracking\b", re.IGNORECASE),
            "Click tracking & analytics",
        ),
        (re.compile(r"\bemail(?:s)?\b", re.IGNORECASE), "Email delivery channel"),
        (re.compile(r"\bsms\b", re.IGNORECASE), "SMS delivery channel"),
        (
            re.compile(r"\b(?:mobile\s+)?push\b(?!\s*back)", re.IGNORECASE),
            "Mobile push notifications",
        ),
        (
            re.compile(r"\b(?:activity\s+|timeline\s+)?feed\b(?!\s*back)", re.IGNORECASE),
            "Timeline feed view",
        ),
        (
            re.compile(r"\b(?:social\s+graph|follow(?:ing|ers)?)\b(?!\s*up)", re.IGNORECASE),
            "Social graph & follow",
        ),
    ]

    NON_FUNC_PATTERNS = [
        (re.compile(r"\b(?:high\s+)?availability\b", re.IGNORECASE), "High availability"),
        (re.compile(r"\b(?:low\s+)?latency\b", re.IGNORECASE), "Low latency targets"),
        (re.compile(r"\bdurability\b", re.IGNORECASE), "Data durability"),
        (
            re.compile(
                r"\b(?:strong|eventual|read[- ]your[- ]writes)?\s*consistency\b", re.IGNORECASE
            ),
            "Consistency requirements",
        ),
        (re.compile(r"\bidempotent|idempotency\b", re.IGNORECASE), "Idempotency"),
        (re.compile(r"\brate\s*limit(?:ing|er)?\b", re.IGNORECASE), "Rate limiting"),
    ]

    def process(self, state: InterviewState, user_message: str) -> InterviewState:
        """Runs structured extraction pass over user_message."""
        # 1. Scale metrics
        for pat in self.SCALE_PATTERNS:
            matches = re.findall(pat, user_message, re.IGNORECASE)
            for m in matches:
                clean = m.strip()
                # Strict check: quote must appear in user message
                if (
                    len(clean) > 2
                    and clean.lower() in user_message.lower()
                    and clean not in state.requirements.scaleEstimates
                ):
                    state.requirements.scaleEstimates.append(clean)

        # 2. Functional requirements
        for pattern, desc in self.FUNC_PATTERNS:
            if pattern.search(user_message) and desc not in state.requirements.functional:
                state.requirements.functional.append(desc)

        # 3. Non-functional requirements
        for pattern, desc in self.NON_FUNC_PATTERNS:
            if pattern.search(user_message) and desc not in state.requirements.nonFunctional:
                state.requirements.nonFunctional.append(desc)

        return state
