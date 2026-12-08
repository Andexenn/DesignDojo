"""Deterministic scale-fact bookkeeping for the requirements phase.

Two jobs, both pure code (no LLM):

1. **Supersede instead of append.** A candidate revising a number ("actually
   500M/month", "remove the 10x") must replace the previous estimate of the same
   field, with an audit entry in ``InterviewState.requirementAmendments``.
2. **Flag order-of-magnitude math errors.** ``100M vehicles/month`` implies about
   39 writes/sec, so a claimed ``40,000 writes/sec`` is ~1,000x too high. The
   claimed figure is never banked and the Analyst says the real number instead of
   only asking for a basis.

Quotes stay verbatim in ``requirements.scaleEstimates`` (the UI and scorecard read
them); the parsed atoms only drive supersede/dedupe decisions.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from designdojo.constants.architecture import SECONDS_PER_DAY, SECONDS_PER_MONTH

# A revision restates a fact rather than adding a new one.
_REVISION_RE = re.compile(
    r"\b(?:actually|instead|go\s+back|revert|scratch\s+that|correction|correct\s+that|"
    r"remove|drop|forget|no\s+longer|not\s+anymore|change\s+(?:it|that)\s+to|"
    r"make\s+it|update\s+that\s+to)\b",
    re.IGNORECASE,
)

_MULTIPLIER_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*x\b", re.IGNORECASE)
_VOLUME_RE = re.compile(
    r"\b(\d[\d,.]*)\s*(k|m|b|thousand|million|billion)?\s*"
    r"(?:[a-z][\w-]*\s+){0,4}?(?:per|a|/)\s*(month|mo|day|daily|sec|second)\b",
    re.IGNORECASE,
)
_WRITE_QPS_RE = re.compile(
    r"\b(\d[\d,.]*)\s*(k|m|thousand|million)?\s*"
    r"(?:writes?|inserts?|creates?)\s*(?:/|per\s+|a\s+)\s*(?:sec|second)\b",
    re.IGNORECASE,
)
_RATIO_RE = re.compile(
    r"\b(\d+)\s*:\s*(\d+)\b(?:\s*(?:read|write|reads|writes|to|:)\b)?", re.IGNORECASE
)
_LATENCY_RE = re.compile(
    r"\b(?:p9[05]|p99|latency)?\s*(?:under|<|below|<=)?\s*(\d+(?:\.\d+)?)\s*(ms|milliseconds?|s|seconds?)\b",
    re.IGNORECASE,
)
_RETENTION_RE = re.compile(
    r"\b(\d+)\s*\+?\s*(year|years|month|months)\b(?:\s*(?:retention|retain))?",
    re.IGNORECASE,
)
_DAU_RE = re.compile(
    r"\b(\d[\d,.]*)\s*(k|m|b|thousand|million|billion)?\s*(?:dau|daily\s+active\s+users?)\b",
    re.IGNORECASE,
)

_UNIT_MULTIPLIERS = {
    "k": 1_000.0,
    "thousand": 1_000.0,
    "m": 1_000_000.0,
    "million": 1_000_000.0,
    "b": 1_000_000_000.0,
    "billion": 1_000_000_000.0,
}

# A claim this far from the volume-derived write rate is a math error, not a peak.
MAGNITUDE_FACTOR = 10.0

# Peak/per-node wording is a different quantity than the aggregate write rate.
_PEAK_SCOPE_RE = re.compile(
    r"\b(?:per\s+gantry|gantry|per\s+region|per\s+node|peak|burst|spike|fan[- ]?out)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ScaleAtom:
    field: str
    value: float
    text: str


@dataclass(frozen=True)
class ScaleMismatch:
    """A claimed write rate that contradicts the volume it claims to derive from."""

    volume_text: str
    implied_per_sec: float
    claimed_text: str
    claimed_per_sec: float

    @property
    def factor(self) -> float:
        if self.claimed_per_sec <= 0 or self.implied_per_sec <= 0:
            return float("inf")
        ratio = self.claimed_per_sec / self.implied_per_sec
        return ratio if ratio >= 1.0 else 1.0 / ratio

    def correction(self) -> str:
        implied = _fmt_rate(self.implied_per_sec)
        claimed = _fmt_rate(self.claimed_per_sec)
        factor = self.factor
        factor_text = f"{factor:,.0f}x" if factor < 1_000 else f"{factor:,.0f}x"
        return (
            f"{self.volume_text} is about {implied} writes/sec, not {claimed} — "
            f"that is off by roughly {factor_text}. Re-derive the write volume from the "
            "monthly total before we bank it. What is your corrected write target?"
        )


def _scaled(num_str: str, unit: str | None) -> float:
    base = float(str(num_str).replace(",", ""))
    return base * _UNIT_MULTIPLIERS.get((unit or "").lower(), 1.0)

def _fmt_rate(value: float) -> str:
    if value >= 1_000:
        return f"{value:,.0f}"
    if value >= 10:
        return f"{value:,.0f}"
    return f"{value:,.1f}".rstrip("0").rstrip(".")


def parse_scale_atoms(text: str) -> list[ScaleAtom]:
    """Extracts the comparable facts from a (verbatim) scale quote."""
    if not text:
        return []
    atoms: list[ScaleAtom] = []

    for m in _MULTIPLIER_RE.finditer(text):
        atoms.append(ScaleAtom("multiplier", float(m.group(1)), m.group(0)))

    for m in _VOLUME_RE.finditer(text):
        period = (m.group(3) or "").lower()
        field = "volume_per_day" if period in ("day", "daily") else "volume_per_month"
        atoms.append(ScaleAtom(field, _scaled(m.group(1), m.group(2)), m.group(0)))

    for m in _WRITE_QPS_RE.finditer(text):
        atoms.append(ScaleAtom("write_qps", _scaled(m.group(1), m.group(2)), m.group(0)))

    for m in _RATIO_RE.finditer(text):
        left, right = float(m.group(1)), float(m.group(2))
        if right > 0:
            atoms.append(ScaleAtom("read_write_ratio", left / right, m.group(0)))

    for m in _LATENCY_RE.finditer(text):
        unit = m.group(2).lower()
        value = float(m.group(1))
        atoms.append(
            ScaleAtom(
                "latency_p99_ms",
                value if unit.startswith("ms") else value * 1000.0,
                m.group(0),
            )
        )

    for m in _RETENTION_RE.finditer(text):
        unit = m.group(2).lower()
        value = float(m.group(1))
        atoms.append(
            ScaleAtom(
                "retention_months",
                value if unit.startswith("month") else value * 12.0,
                m.group(0),
            )
        )

    for m in _DAU_RE.finditer(text):
        atoms.append(ScaleAtom("dau", _scaled(m.group(1), m.group(2)), m.group(0)))

    # Longest/strongest atom first so a quote maps to one field deterministically.
    atoms.sort(key=lambda atom: -len(atom.text))
    return atoms


def primary_atom(text: str) -> ScaleAtom | None:
    atoms = parse_scale_atoms(text)
    return atoms[0] if atoms else None


def find_write_mismatch(
    text: str,
    banked: Iterable[str] = (),
    *,
    factor: float = MAGNITUDE_FACTOR,
) -> ScaleMismatch | None:
    """Returns a mismatch when a claimed write rate is off by >= ``factor``.

    The baseline is the volume stated in this turn, else the latest banked volume.
    Peak/per-node numbers (``5000 QPS per gantry``) are a different quantity and are
    never flagged.
    """
    if not text or _PEAK_SCOPE_RE.search(text):
        return None

    volume_match = _VOLUME_RE.search(text)
    volume_text = volume_match.group(0).strip() if volume_match else ""
    if volume_match:
        period = (volume_match.group(3) or "").lower()
        per_sec = _scaled(volume_match.group(1), volume_match.group(2)) / (
            SECONDS_PER_DAY if period in ("day", "daily") else SECONDS_PER_MONTH
        )
    else:
        per_sec = 0.0
        for estimate in banked:
            vm = _VOLUME_RE.search(estimate)
            if not vm:
                continue
            period = (vm.group(3) or "").lower()
            per_sec = _scaled(vm.group(1), vm.group(2)) / (
                SECONDS_PER_DAY if period in ("day", "daily") else SECONDS_PER_MONTH
            )
            volume_text = vm.group(0).strip()
            if per_sec > 0:
                break

    if per_sec <= 0:
        return None

    claims = list(_WRITE_QPS_RE.finditer(text))
    if not claims:
        return None

    implied = per_sec
    for claim in claims:
        claimed = _scaled(claim.group(1), claim.group(2))
        if claimed <= 0:
            continue
        ratio = claimed / implied if implied > 0 else float("inf")
        if ratio >= factor or ratio <= (1.0 / factor):
            return ScaleMismatch(
                volume_text=volume_text,
                implied_per_sec=implied,
                claimed_text=claim.group(0).strip(),
                claimed_per_sec=claimed,
            )
    return None


def _is_revision(text: str) -> bool:
    return bool(_REVISION_RE.search(text or ""))


def supersede_scale_estimates(
    estimates: list[str],
    new_text: str,
    *,
    turn: int = 0,
    stage: str = "",
    amendments: list[dict[str, Any]] | None = None,
    context: str | None = None,
) -> list[str]:
    """Returns ``estimates`` with superseded fields replaced by ``new_text``.

    ``new_text`` is the verbatim quote being banked; ``context`` is the candidate's
    full message, used only to detect revision wording ("go back", "actually") that
    the extracted quote may have dropped. Existing estimates of the same field with a
    different value are removed and logged in ``amendments``. A revision that
    withdraws a multiplier ("remove the 10x") drops it with ``new: None``.
    """
    text = (new_text or "").strip()
    if not text:
        return estimates

    log = amendments if amendments is not None else []
    revision_quote = _is_revision(text)
    revision_context = revision_quote or bool(context and _is_revision(context))
    quote_text = (context or text)[:160]
    context_has_multiplier = bool(context) and any(
        atom.field == "multiplier" for atom in parse_scale_atoms(context or "")
    )
    new_atoms = parse_scale_atoms(text)
    new_fields = {atom.field: atom for atom in new_atoms}

    kept: list[str] = []
    logged = 0
    for estimate in estimates:
        atoms = parse_scale_atoms(estimate)
        superseded_by: ScaleAtom | None = None
        for atom in atoms:
            incoming = new_fields.get(atom.field)
            if incoming is None:
                continue
            if not _same_value(atom, incoming):
                superseded_by = incoming
                break

        # A revision that names no multiplier withdraws any banked multiplier.
        if (
            superseded_by is None
            and revision_context
            and not context_has_multiplier
            and "multiplier" not in new_fields
            and any(atom.field == "multiplier" for atom in atoms)
        ):
            superseded_by = ScaleAtom("multiplier", 0.0, "")

        if superseded_by is None:
            kept.append(estimate)
            continue

        _log_amendment(
            log,
            {
                "turn": turn,
                "stage": stage,
                "field": superseded_by.field,
                "old": estimate,
                "new": text if superseded_by.text else None,
                "quote": quote_text,
                "reason": "superseded_by_candidate",
            },
        )
        logged += 1

    if revision_quote and logged == 0 and new_atoms:
        # A revision quote that only adds a new field is still an amendment event:
        # keep the audit trail ("every revision is recorded"), with old=None.
        primary = new_atoms[0]
        _log_amendment(
            log,
            {
                "turn": turn,
                "stage": stage,
                "field": primary.field,
                "old": None,
                "new": text,
                "quote": text[:160],
                "reason": "recorded_revision",
            },
        )

    kept = _append_unique(kept, text) if (
        not new_atoms or any(not _represented(kept, atom) for atom in new_atoms)
    ) else kept
    return kept

def _log_amendment(log: list[dict[str, Any]], entry: dict[str, Any]) -> None:
    """Appends an audit entry unless an identical one already exists (idempotent)."""
    key = (
        entry.get("turn"),
        entry.get("field"),
        entry.get("old"),
        entry.get("new"),
        entry.get("quote"),
    )
    for existing in log:
        if (
            existing.get("turn"),
            existing.get("field"),
            existing.get("old"),
            existing.get("new"),
            existing.get("quote"),
        ) == key:
            return
    log.append(entry)


def _represented(estimates: list[str], atom: ScaleAtom) -> bool:
    for estimate in estimates:
        for existing in parse_scale_atoms(estimate):
            if existing.field == atom.field and _same_value(existing, atom):
                return True
    return False


def _same_value(a: ScaleAtom, b: ScaleAtom) -> bool:
    if a.value == b.value:
        return True
    if a.value <= 0 or b.value <= 0:
        return False
    return math.isclose(a.value, b.value, rel_tol=0.01)


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _append_unique(items: list[str], value: str) -> list[str]:
    key = _normalize(value)
    if not key:
        return items
    for item in items:
        if _normalize(item) == key:
            return items
    return [*items, value]


def remember_scale_dispute(
    route: dict[str, Any],
    mismatch: ScaleMismatch,
    *,
    limit: int = 5,
) -> None:
    """Records a rejected claim (never banked) so the UI/traces can explain why."""
    disputes = route.setdefault("scale_disputes", [])
    if not isinstance(disputes, list):
        disputes = []
        route["scale_disputes"] = disputes
    key = mismatch.claimed_text.lower()
    for item in disputes:
        if isinstance(item, dict) and str(item.get("claimed", "")).lower() == key:
            return
    disputes.append(
        {
            "volume": mismatch.volume_text,
            "implied_writes_per_sec": round(mismatch.implied_per_sec, 2),
            "claimed": mismatch.claimed_text,
            "claimed_writes_per_sec": round(mismatch.claimed_per_sec, 2),
            "factor": round(mismatch.factor, 1),
        }
    )
    del disputes[:-limit]


def record_scale_rejection(
    state: Any,
    mismatch: ScaleMismatch,
    *,
    quote: str = "",
) -> None:
    """Persists a rejected math claim: transient dispute + permanent audit entry."""
    remember_scale_dispute(state.route, mismatch)
    _log_amendment(
        state.requirementAmendments,
        {
            "turn": state.turnCount,
            "stage": state.stage,
            "field": "write_qps",
            "old": mismatch.claimed_text,
            "new": None,
            "quote": (quote or mismatch.claimed_text)[:160],
            "reason": "rejected_math_error",
        },
    )
