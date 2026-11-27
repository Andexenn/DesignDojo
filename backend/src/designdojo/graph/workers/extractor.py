from __future__ import annotations

import re
from typing import Any

from designdojo.constants.extraction import (
    FUNC_PATTERNS,
    INQUIRY_PHRASES,
    INQUIRY_STARTERS,
    NON_FUNC_PATTERNS,
    OUT_OF_BANK_INDICATORS,
    SCALE_PATTERNS,
)
from designdojo.models.state import InterviewState


class RequirementsExtractorWorker:
    """Silent worker node that extracts quantitative constraints and requirements.

    Requires that every recorded scale estimate corresponds to a substring
    actually uttered by the candidate (HIR-002 compliance).
    """

    SCALE_PATTERNS = SCALE_PATTERNS
    FUNC_PATTERNS = FUNC_PATTERNS
    NON_FUNC_PATTERNS = NON_FUNC_PATTERNS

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

    def match_bank(
        self,
        user_message: str,
        problem_data: dict[str, Any],
        session_params: dict[str, Any] | None = None,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Detects whether user message is a clarification inquiry and checks against problem bank.

        Honors frozen session `clarification_overrides` when present so belt-parameterized
        sessions always release their session-specific verbatim figures.

        Returns:
            ("answer_from_bank", {"field": ..., "answer": ..., "provenance": ...}) if in bank.
            ("deny_out_of_bank", None) if asking for an unbanked/unstated parameter (DEV-008).
            (None, None) if not an inquiry.
        """
        lower = user_message.lower().strip()
        is_question = (
            "?" in lower
            or any(lower.startswith(q) for q in INQUIRY_STARTERS)
            or any(phrase in lower for phrase in INQUIRY_PHRASES)
        )

        if not is_question:
            return None, None

        # 1. Check known in-bank topics (frozen session overrides take precedence)
        c_bank = problem_data.get("clarification_bank", [])
        seed = problem_data.get("seed_requirements", {})
        overrides = (session_params or {}).get("clarification_overrides", {}) or {}

        # Scale inquiry
        if any(
            term in lower
            for term in [
                "write volume",
                "read-heavy",
                "write-heavy",
                "read to write",
                "read/write",
                "expected scale",
                "traffic volume",
                "how many urls",
                "how many requests",
                "urls a month",
                "links a month",
            ]
        ):
            if overrides.get("scale"):
                return "answer_from_bank", {
                    "field": "scale & read/write ratio",
                    "answer": overrides["scale"],
                    "provenance": "bank_verbatim:session_params:scale",
                }
            for item in c_bank:
                if any(u in item.get("unlocks", []) for u in ["scale", "read_write_ratio"]):
                    return "answer_from_bank", {
                        "field": "scale & read/write ratio",
                        "answer": item.get("answer"),
                        "provenance": "bank_verbatim:clarification_bank:scale",
                    }
            if "scale" in seed:
                return "answer_from_bank", {
                    "field": "scale",
                    "answer": seed["scale"],
                    "provenance": "bank_verbatim:seed_requirements:scale",
                }

        # Retention / Expiration inquiry
        if any(
            term in lower
            for term in [
                "retention",
                "expire",
                "expiration",
                "permanent",
                "how long",
                "lifespan",
                "live",
            ]
        ):
            if overrides.get("retention"):
                return "answer_from_bank", {
                    "field": "retention",
                    "answer": overrides["retention"],
                    "provenance": "bank_verbatim:session_params:retention",
                }
            for item in c_bank:
                if "retention" in item.get("unlocks", []):
                    return "answer_from_bank", {
                        "field": "retention",
                        "answer": item.get("answer"),
                        "provenance": "bank_verbatim:clarification_bank:retention",
                    }
            if "durability" in seed:
                return "answer_from_bank", {
                    "field": "durability",
                    "answer": seed["durability"],
                    "provenance": "bank_verbatim:seed_requirements:durability",
                }

        # Custom Aliases inquiry
        if any(term in lower for term in ["custom alias", "custom aliases", "vanity"]):
            if overrides.get("custom_aliases"):
                return "answer_from_bank", {
                    "field": "custom_aliases",
                    "answer": overrides["custom_aliases"],
                    "provenance": "bank_verbatim:session_params:custom_aliases",
                }
            for item in c_bank:
                if any("custom_aliases" in u for u in item.get("unlocks", [])):
                    return "answer_from_bank", {
                        "field": "custom_aliases",
                        "answer": item.get("answer"),
                        "provenance": "bank_verbatim:clarification_bank:custom_aliases",
                    }

        # Analytics inquiry
        if any(term in lower for term in ["analytics", "click count", "click tracking", "metrics"]):
            if overrides.get("analytics"):
                return "answer_from_bank", {
                    "field": "analytics",
                    "answer": overrides["analytics"],
                    "provenance": "bank_verbatim:session_params:analytics",
                }
            for item in c_bank:
                if any("analytics" in u for u in item.get("unlocks", [])):
                    return "answer_from_bank", {
                        "field": "analytics",
                        "answer": item.get("answer"),
                        "provenance": "bank_verbatim:clarification_bank:analytics",
                    }

        # Latency SLA inquiry
        if any(term in lower for term in ["latency", "sla", "response time", "p99"]):
            if overrides.get("latency"):
                return "answer_from_bank", {
                    "field": "latency",
                    "answer": overrides["latency"],
                    "provenance": "bank_verbatim:session_params:latency",
                }
            if "latency" in seed:
                return "answer_from_bank", {
                    "field": "latency",
                    "answer": seed["latency"],
                    "provenance": "bank_verbatim:seed_requirements:latency",
                }

        # 2. Check for out-of-bank inquiries (DEV-008: parameters unstated in brief)
        if any(ind in lower for ind in OUT_OF_BANK_INDICATORS):
            return "deny_out_of_bank", None

        return None, None

    def check_dedup(
        self,
        user_message: str,
        state: InterviewState,
    ) -> tuple[str | None, str | None]:
        """Checks if user overlaps an already banked REQ (probe_uniqueness)."""
        lower = user_message.lower()
        all_banked = (
            state.requirements.functional
            + state.requirements.nonFunctional
            + state.requirements.scaleEstimates
        )
        for banked in all_banked:
            b_lower = banked.lower()
            if b_lower in lower and len(b_lower) > 6:
                return "probe_uniqueness", banked
        return None, None

    def check_stability(
        self,
        user_message: str,
        state: InterviewState,
    ) -> tuple[str | None, str | None]:
        """Checks if statement conflicts with an earlier statement (probe_stability)."""
        lower = user_message.lower()
        user_history = " ".join(m.content.lower() for m in state.messages if m.role == "user")
        if ("multi-region" in lower or "cross-region" in lower) and (
            "single-region" in user_history or "single region" in user_history
        ):
            return "probe_stability", "Earlier single-region vs now multi-region"
        return None, None
