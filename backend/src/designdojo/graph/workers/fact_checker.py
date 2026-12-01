from __future__ import annotations

import re
from typing import Any

from designdojo.constants.architecture import SECONDS_PER_DAY, SECONDS_PER_MONTH
from designdojo.models.state import InterviewState

UNIT_MULTIPLIERS: dict[str, float] = {
    "k": 1_000.0,
    "thousand": 1_000.0,
    "m": 1_000_000.0,
    "million": 1_000_000.0,
    "b": 1_000_000_000.0,
    "billion": 1_000_000_000.0,
}

VOLUME_RE = re.compile(
    r"(\d[\d,.]*)\s*(k|m|b|thousand|million|billion)?\s*"
    r"(?:(?:new|active|total|daily|monthly|shortened)\s+)*"
    r"(?:urls?|links?|posts?|notifications?|requests?|events?|messages?|dau)\s*"
    r"(?:/|\s+(?:per|a)\s+)?(mo|month|day|daily|sec|second)?",
    re.IGNORECASE,
)
QPS_CLAIM_RE = re.compile(
    r"\b(\d[\d,.]*)\s*(k|m|thousand|million)?\s*"
    r"(?:writes?|reads?|requests?|qps|rps|tps)(?:\s*(?:/|(?:per|a)\s+)(?:sec|second))?\b",
    re.IGNORECASE,
)
DAU_CLAIM_RE = re.compile(
    r"\b(\d[\d,.]*)\s*(k|m|b|thousand|million|billion)?\s*(?:dau|daily active users?)\b",
    re.IGNORECASE,
)


def _scaled_number(num_str: str, unit_str: str | None) -> float:
    base = float(num_str.replace(",", ""))
    mult = UNIT_MULTIPLIERS.get((unit_str or "").lower(), 1.0)
    return base * mult


def _infer_baseline_writes_per_sec(state: InterviewState) -> tuple[float | None, str]:
    """Derives expected writes/sec baseline from frozen `session_params` or banked scale."""
    overrides = (state.session_params or {}).get("clarification_overrides", {}) or {}
    sources: list[str] = []
    if overrides.get("scale"):
        sources.append(str(overrides["scale"]))
    if state.requirements.scaleEstimates:
        sources.extend(state.requirements.scaleEstimates)

    combined = " ".join(sources)
    if not combined.strip():
        return None, ""

    for m in VOLUME_RE.finditer(combined):
        raw = m.group(0).strip()
        val = _scaled_number(m.group(1), m.group(2))
        period = (m.group(3) or "").lower()
        if period in ("mo", "month") or "month" in combined.lower():
            wps = val / SECONDS_PER_MONTH
            return wps, f"{raw} (~{max(0.01, round(wps, 1)):g} writes/sec)"
        if period in ("day", "daily") or "day" in combined.lower() or "dau" in raw.lower():
            wps = val / SECONDS_PER_DAY
            return wps, f"{raw} (~{max(0.01, round(wps, 1)):g} ops/sec)"
        if period in ("sec", "second"):
            return val, raw

    return None, ""


class FactCheckerWorker:
    """Silent worker node that checks candidate claims against canon facts (EDGE-001, EDGE-004)."""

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

        bare_scale_pats = [
            (
                r"\b(\d+[\d,.]*\s*(?:[kmb]|thousand|million|billion)?\s*"
                r"(?:writes?|reads?|requests?|qps|rps|tps)(?:\s*(?:/|(?:per|a)\s+)(?:sec|second))?)\b"
            ),
            r"\b(\d+[\d,.]*\s*(?:tb|gb|pb)\s*(?:storage|data|year|month)?)\b",
        ]

        found_claim: str | None = None
        for pat in bare_scale_pats:
            m = re.search(pat, lower)
            if m:
                found_claim = m.group(1).strip()
                break

        if not found_claim:
            return None, None

        basis_indicators = [
            "derived",
            "derive",
            "based on",
            "from the brief",
            "stated in",
            "100m",
            "100k",
            "10m",
            "500m",
            "divided by",
            "2.6 million",
            "2.6m",
            "2.592",
            "86,400",
            "86400",
            "roughly",
            "because",
            "assuming 10:1",
            "read to write",
            "per month",
            "per day",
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
        """Detects implausible scale ratios against session baseline or intra-turn DAU math."""
        lower = user_message.lower()

        # 1. Intra-turn DAU vs QPS sanity check (EDGE-004: e.g. 500M DAU with 10 QPS)
        dau_match = DAU_CLAIM_RE.search(lower)
        qps_match = QPS_CLAIM_RE.search(lower)
        if dau_match and qps_match:
            dau_val = _scaled_number(dau_match.group(1), dau_match.group(2))
            qps_val = _scaled_number(qps_match.group(1), qps_match.group(2))
            # Even 1 request per user per day implies dau_val / 86,400 QPS
            min_expected_qps = dau_val / SECONDS_PER_DAY
            if min_expected_qps >= 100 and qps_val < (min_expected_qps / 10.0):
                return "magnitude_probe", {
                    "earlier": (
                        f"{dau_match.group(0).strip()} "
                        f"(~{int(round(min_expected_qps)):,}+ QPS at 1 req/day)"
                    ),
                    "current": qps_match.group(0).strip(),
                }

        # 2. Dynamic session-baseline check (uses session_params preset OR banked estimates)
        baseline_wps, baseline_label = _infer_baseline_writes_per_sec(state)
        if baseline_wps and baseline_wps > 0 and qps_match:
            claimed_qps = _scaled_number(qps_match.group(1), qps_match.group(2))
            # For reads/sec allow a generous 10x-20x multiplier before flagging extreme 100x skew;
            # >= 50x above base w/s or <= 0.02x below base w/s triggers reconciliation.
            ratio = claimed_qps / baseline_wps
            is_read_claim = "read" in qps_match.group(0).lower()
            upper_bound = 250.0 if is_read_claim else 50.0
            if ratio >= upper_bound or (ratio <= 0.02 and claimed_qps > 0):
                return "magnitude_probe", {
                    "earlier": baseline_label,
                    "current": qps_match.group(0).strip(),
                }

        # 3. Dynamic storage magnitude outlier guard (uses derived annual_storage_gb when present)
        storage_match = re.search(r"\b(\d+(?:\.\d+)?)\s*(tb|pb)\b", lower)
        if storage_match:
            claimed_gb = float(storage_match.group(1)) * (
                1_000_000.0 if storage_match.group(2) == "pb" else 1_000.0
            )
            derived = (state.session_params or {}).get("derived_scale_metrics") or {}
            annual_gb = float(derived.get("annual_storage_gb") or 0.0)
            if annual_gb > 0 and claimed_gb >= max(25_000.0, annual_gb * 25.0):
                return "magnitude_probe", {
                    "earlier": baseline_label or f"~{annual_gb:.0f}GB/yr derived storage",
                    "current": storage_match.group(0),
                }
            if annual_gb <= 0 and claimed_gb >= 40_000.0:
                scale_est = " ".join(state.requirements.scaleEstimates).lower()
                if "100m" in scale_est or "40" in scale_est or "10:1" in scale_est:
                    return "magnitude_probe", {
                        "earlier": baseline_label or "banked scale baseline (~600GB/yr)",
                        "current": storage_match.group(0),
                    }

        return None, None
