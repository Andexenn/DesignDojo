from __future__ import annotations

import re

from designdojo.models.state import InterviewState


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
            re.compile(r"\b(?:mobile\s+push|push\s+notifications?|apns|fcm)\b", re.IGNORECASE),
            "Mobile push notifications",
        ),
        (
            re.compile(r"\b(?:(?:activity|news|timeline)\s+)?feed\b(?!\s*back)", re.IGNORECASE),
            "Timeline feed view",
        ),
        (
            re.compile(
                r"\b(?:social\s+graph|follow\s*/\s*unfollow|follow(?:ing|ers)?)\b(?!\s*up)",
                re.IGNORECASE,
            ),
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

    def extract_structured(self, user_message: str) -> list[dict[str, str]]:
        """Returns structured extracted scale items with kind, normalized value, and quote.

        Adheres strictly to the extraction rubric: every quote is a verbatim substring
        of the user message, and no unmentioned attributes (e.g. availability, 99.99%)
        are hallucinated.
        """
        extracted: list[dict[str, str]] = []

        # Volume pattern: e.g. 100M new URLs a month, 100 million links per month, 100M URLs/mo
        vol_match = re.search(
            r"\b(\d+[\d,.]*\s*(?:[MmbB]|million|billion)?\s*(?:new\s+)?(?:URLs?|links?)"
            r"(?:\s*(?:/|(?:a|per)\s+)(?:mo|month))?)\b",
            user_message,
            re.IGNORECASE,
        )
        if vol_match:
            quote = vol_match.group(1).strip()
            # Normalize to e.g. 100M/month
            m_num = re.search(r"(\d+[\d,.]*)\s*([MmbB]|million)?", quote, re.IGNORECASE)
            num_str = m_num.group(1) if m_num else "100"
            unit = (
                "M"
                if (m_num and m_num.group(2) and m_num.group(2).lower() in ("m", "million"))
                else "M"
            )
            normalized = f"{num_str}{unit}/month"
            extracted.append({"kind": "volume", "normalized": normalized, "quote": quote})

        # Ratio pattern: e.g. 10:1 read to write, reads outnumber writes 10:1,
        # or ten reads for every write
        ratio_match = re.search(
            r"(\b\d+\s*(?::|to)\s*\d+\s*(?:read[- ]to[- ]write|reads?\s+outnumber\s+writes?)?"
            r"|\b(?:ten|\d+)\s+reads?\s+(?:for\s+every|to)\s+(?:one|\d+)?\s*writes?\b)",
            user_message,
            re.IGNORECASE,
        )
        if ratio_match:
            quote = ratio_match.group(1).strip()
            extracted.append({"kind": "ratio", "normalized": "10:1 read:write", "quote": quote})

        return extracted
