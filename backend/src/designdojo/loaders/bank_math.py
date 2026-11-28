"""Pure-stdlib derived scale math, frozen session bank resolution, and difficulty engine.

Zero third-party imports so CLI/CI registry gates (`scripts/validate_data.py`,
`scripts/validate_bank_entry.py`) share the exact runtime math & C1 resolution logic
without requiring Pydantic or runtime dependencies.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from designdojo.constants.architecture import (
    DEFAULT_PEAK_FACTOR,
    DEFAULT_RECORD_BYTES,
    SECONDS_PER_DAY,
    SECONDS_PER_MONTH,
)
from designdojo.constants.interview import (
    BELT_ORDER,
    BELT_RANK,
    BELT_SCORE_THRESHOLDS,
    DEFAULT_DIFFICULTY_WEIGHTS,
)

DIFFICULTY_BY_CEILING: dict[str, str] = {
    "white": "beginner",
    "yellow": "beginner",
    "green": "beginner",
    "blue": "intermediate",
    "black": "advanced",
}

OVERRIDE_UNLOCK_MAP: dict[str, tuple[str, ...]] = {
    "scale": ("scale", "read_write_ratio", "graph_shape"),
    "retention": ("retention", "durability"),
    "consistency": ("consistency",),
    "scope:channels": ("scope:channels", "channels"),
    "identification": ("identification",),
    "third_party_sla": ("third_party_sla", "latency", "sla"),
    "retry_and_billing": ("retry_and_billing",),
    "gate_policy": ("gate_policy",),
}

OVERRIDE_SEED_MAP: dict[str, tuple[str, ...]] = {
    "scale": ("scale",),
    "retention": ("durability", "retention"),
    "consistency": ("consistency",),
    "identification": ("identification",),
    "third_party_sla": ("third_party_sla", "latency"),
}


@dataclass(frozen=True)
class DifficultyReport:
    score: float
    belt: str
    raw_belt: str
    canonical_survives: bool
    breakdown: dict[str, float] = field(default_factory=dict)


def get_brief_belt_range(problem_data: dict[str, Any]) -> tuple[str, str]:
    """Extracts structural (floor_belt, ceiling_belt) from brief metadata."""
    belt_range = problem_data.get("belt_range") or {}
    default_belt = str(problem_data.get("belt", "white")).lower()
    if default_belt not in BELT_RANK:
        default_belt = "white"

    floor_belt = str(belt_range.get("floor", default_belt)).lower()
    ceiling_belt = str(belt_range.get("ceiling", default_belt)).lower()
    if floor_belt not in BELT_RANK:
        floor_belt = default_belt
    if ceiling_belt not in BELT_RANK:
        ceiling_belt = "black"
    if BELT_RANK[floor_belt] > BELT_RANK[ceiling_belt]:
        floor_belt, ceiling_belt = ceiling_belt, floor_belt
    return floor_belt, ceiling_belt


def derive_brief_labels(floor_belt: str, ceiling_belt: str) -> tuple[str, str]:
    """Derives backward-compatible summary (default_belt, difficulty) from belt_range."""
    if floor_belt == "white" and ceiling_belt == "green":
        return "white", "beginner"
    if floor_belt == "yellow" and ceiling_belt == "blue":
        return "green", "intermediate"
    if floor_belt == "yellow" and ceiling_belt == "black":
        return "blue", "advanced"
    return floor_belt, DIFFICULTY_BY_CEILING.get(ceiling_belt, "intermediate")


def clamp_belt_to_range(belt: str, floor_belt: str, ceiling_belt: str) -> str:
    """Clamps a belt cleanly into [floor_belt, ceiling_belt]."""
    norm = belt.lower().strip()
    if norm not in BELT_RANK:
        norm = floor_belt
    rank = BELT_RANK[norm]
    rank = max(BELT_RANK[floor_belt], min(BELT_RANK[ceiling_belt], rank))
    return BELT_ORDER[rank]


def extract_parameter_tuples(problem_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Extracts tuple-list parameters (supports modern list & legacy dict fallback)."""
    struct_meta = problem_data.get("structural_metadata") or {}
    tuples = struct_meta.get("parameter_tuples")
    if isinstance(tuples, list) and tuples:
        return [dict(t) for t in tuples]

    presets = struct_meta.get("parameter_presets") or {}
    if isinstance(presets, dict) and presets:
        return [
            {**dict(cfg), "tuple_id": str(name), "calibrated_belt": str(name)}
            for name, cfg in presets.items()
        ]
    return []


def derive_scale_metrics(scale_input: dict[str, Any]) -> dict[str, Any]:
    """Computes QPS, read load, storage growth, and key-space runway purely in code."""
    if not scale_input:
        return {}

    peak_factor = float(scale_input.get("peak_factor", DEFAULT_PEAK_FACTOR))
    record_bytes = int(scale_input.get("record_bytes", DEFAULT_RECORD_BYTES))
    if peak_factor <= 0 or record_bytes <= 0:
        raise ValueError("scale_input peak_factor and record_bytes must be positive.")

    period_unit = "month"
    if "writes_per_month" in scale_input:
        monthly_writes = float(scale_input["writes_per_month"])
        if monthly_writes <= 0:
            raise ValueError("writes_per_month must be positive.")
        daily_writes = monthly_writes / 30.0
        annual_writes = monthly_writes * 12.0
        writes_per_sec_avg = monthly_writes / SECONDS_PER_MONTH
    elif any(k in scale_input for k in ("writes_per_day", "vehicles_per_day", "posts_per_day")):
        period_unit = "day"
        raw_day = (
            scale_input.get("writes_per_day")
            or scale_input.get("vehicles_per_day")
            or scale_input.get("posts_per_day")
        )
        daily_writes = float(raw_day)
        if daily_writes <= 0:
            raise ValueError("Daily write volume must be positive.")
        monthly_writes = daily_writes * 30.0
        annual_writes = daily_writes * 365.0
        writes_per_sec_avg = daily_writes / SECONDS_PER_DAY
    else:
        raise ValueError("scale_input must specify writes_per_month or daily volume.")

    writes_per_sec_peak = writes_per_sec_avg * peak_factor

    read_write_ratio = float(scale_input.get("read_write_ratio", 0.0))
    if "reads_per_sec_avg" in scale_input:
        reads_per_sec_avg = float(scale_input["reads_per_sec_avg"])
    elif "feed_reads_per_day" in scale_input:
        reads_per_sec_avg = float(scale_input["feed_reads_per_day"]) / SECONDS_PER_DAY
    else:
        reads_per_sec_avg = writes_per_sec_avg * read_write_ratio
    reads_per_sec_peak = reads_per_sec_avg * peak_factor

    daily_storage_gb = (daily_writes * record_bytes) / 1e9
    monthly_storage_gb = (monthly_writes * record_bytes) / 1e9
    annual_storage_gb = (annual_writes * record_bytes) / 1e9
    retention_years = float(scale_input.get("retention_years", 1.0))

    metrics: dict[str, Any] = {
        "period_unit": period_unit,
        "daily_writes": round(daily_writes, 2),
        "monthly_writes": round(monthly_writes, 2),
        "annual_writes": round(annual_writes, 2),
        "writes_per_sec_avg": round(writes_per_sec_avg, 2),
        "writes_per_sec_peak": round(writes_per_sec_peak, 2),
        "read_write_ratio": read_write_ratio,
        "reads_per_sec_avg": round(reads_per_sec_avg, 2),
        "reads_per_sec_peak": round(reads_per_sec_peak, 2),
        "record_bytes": record_bytes,
        "daily_storage_gb": round(daily_storage_gb, 4),
        "monthly_storage_gb": round(monthly_storage_gb, 4),
        "annual_storage_gb": round(annual_storage_gb, 3),
        "retention_years": retention_years,
        "retention_total_tb": round((annual_storage_gb * max(retention_years, 1.0)) / 1000.0, 3),
        "peak_factor": peak_factor,
    }

    if "key_alphabet_size" in scale_input and "key_length" in scale_input:
        alpha = int(scale_input["key_alphabet_size"])
        length = int(scale_input["key_length"])
        key_space = alpha**length
        runway_years = key_space / annual_writes
        metrics["key_space_total"] = key_space
        metrics["key_space_runway_years"] = round(runway_years, 1)

    if "bridges" in scale_input and int(scale_input["bridges"]) > 0:
        bridges = int(scale_input["bridges"])
        metrics["bridges"] = bridges
        metrics["per_bridge_writes_per_sec_avg"] = round(writes_per_sec_avg / bridges, 2)
        metrics["per_bridge_writes_per_sec_peak"] = round(writes_per_sec_peak / bridges, 2)

    if "plazas" in scale_input and int(scale_input["plazas"]) > 0:
        plazas = int(scale_input["plazas"])
        metrics["plazas"] = plazas
        metrics["per_plaza_writes_per_sec_avg"] = round(writes_per_sec_avg / plazas, 2)
        metrics["per_plaza_writes_per_sec_peak"] = round(writes_per_sec_peak / plazas, 2)

    return metrics


def derive_scale_facts(
    problem_data: dict[str, Any],
    params: dict[str, Any] | None = None,
) -> list[str]:
    """Derives session-specific numerical scale facts from a parameter tuple."""
    scale_input = dict((params or {}).get("scale_input") or {})
    if not scale_input:
        tuples = extract_parameter_tuples(problem_data)
        if tuples:
            scale_input = dict(tuples[-1].get("scale_input") or {})

    if not scale_input:
        return []

    m = derive_scale_metrics(scale_input)
    facts: list[str] = [
        (
            f"Derived write throughput: {m['writes_per_sec_avg']} writes/sec average "
            f"(~{m['writes_per_sec_peak']} writes/sec at {m['peak_factor']}x peak)."
        ),
    ]
    if m["reads_per_sec_avg"] > 0:
        facts.append(
            f"Derived read throughput: {m['reads_per_sec_avg']} reads/sec average "
            f"(~{m['reads_per_sec_peak']} reads/sec peak)."
        )
    facts.append(
        f"Derived storage ({m['record_bytes']}B/record): {m['daily_storage_gb']} GB/day, "
        f"{m['monthly_storage_gb']} GB/month, {m['annual_storage_gb']} GB/year "
        f"(~{m['retention_total_tb']} TB over {m['retention_years']} yr retention)."
    )
    if "key_space_total" in m:
        facts.append(
            f"Derived key space: {m['key_space_total']:,} codes "
            f"(~{m['key_space_runway_years']:,} years runway at current annual write rate)."
        )
    if "bridges" in m:
        facts.append(
            f"Derived toll bridge load ({m['bridges']} bridges): "
            f"{m['per_bridge_writes_per_sec_avg']} avg / "
            f"{m['per_bridge_writes_per_sec_peak']} peak passages/sec per average bridge."
        )
    if "plazas" in m:
        facts.append(
            f"Derived toll plaza distribution ({m['plazas']} plazas): "
            f"{m['per_plaza_writes_per_sec_avg']} avg / "
            f"{m['per_plaza_writes_per_sec_peak']} peak passages/sec per average plaza."
        )
    return facts


def resolve_frozen_bank(
    problem_data: dict[str, Any],
    chosen_params: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Resolves a single contradiction-free frozen bank at session-init (C1)."""
    overrides = dict(chosen_params.get("clarification_overrides") or {})
    resolved_bank = deepcopy(list(problem_data.get("clarification_bank") or []))
    resolved_seed = deepcopy(dict(problem_data.get("seed_requirements") or {}))

    covered_overrides: set[str] = set()
    for item in resolved_bank:
        unlocks = [str(u) for u in item.get("unlocks", [])]
        for ov_key, ov_val in overrides.items():
            accepted = OVERRIDE_UNLOCK_MAP.get(ov_key, (ov_key,))
            if any(u in accepted for u in unlocks):
                item["answer"] = str(ov_val)
                item["provenance"] = f"session_bank_verbatim:{ov_key}"
                covered_overrides.add(ov_key)
                break

    for ov_key, ov_val in overrides.items():
        if ov_key not in covered_overrides:
            resolved_bank.append(
                {
                    "question": f"Session parameter: {ov_key}",
                    "answer": str(ov_val),
                    "unlocks": [ov_key],
                    "provenance": f"session_bank_verbatim:{ov_key}",
                }
            )
        seed_targets = OVERRIDE_SEED_MAP.get(ov_key, (ov_key,))
        for seed_key in seed_targets:
            if seed_key in resolved_seed:
                resolved_seed[seed_key] = str(ov_val)

    return resolved_bank, resolved_seed


def compute_difficulty_score(
    params: dict[str, Any],
    floor_belt: str = "white",
    ceiling_belt: str = "black",
    weights: dict[str, float] | None = None,
) -> DifficultyReport:
    """Layer-3 code-computed difficulty(session) function (zero LLM judgment)."""
    w = weights or DEFAULT_DIFFICULTY_WEIGHTS

    n_collisions = float(params.get("num_consistency_collisions", 0))
    n_categories = float(params.get("num_completeness_categories", 2))
    n_ticks = float(params.get("num_assumed_basis_ticks_expected", 0))
    n_thresholds = float(params.get("architectural_thresholds_crossed", 0))
    n_stakeholders = float(params.get("num_stakeholders", 1))
    dual_consistency = 2.0 if params.get("realtime_and_eventual_both_required", False) else 0.0
    canonical_survives = bool(params.get("canonical_architecture_survives", True))
    canonical_penalty = 0.0 if canonical_survives else 3.0

    contributions = {
        "consistency_collisions": round(w["w1_collisions"] * n_collisions, 2),
        "completeness_categories": round(w["w2_completeness"] * n_categories, 2),
        "assumed_basis_ticks": round(w["w3_assumed_ticks"] * n_ticks, 2),
        "architectural_thresholds": round(w["w4_arch_thresholds"] * n_thresholds, 2),
        "stakeholders": round(w["w5_stakeholders"] * n_stakeholders, 2),
        "dual_consistency": round(w["w6_dual_consistency"] * dual_consistency, 2),
        "canonical_subversion": round(w["w7_canonical_broken"] * canonical_penalty, 2),
    }
    total = round(sum(contributions.values()), 2)

    raw_belt = "white"
    for belt_name, threshold in BELT_SCORE_THRESHOLDS:
        if total >= threshold:
            raw_belt = belt_name
            break

    bounded_belt = clamp_belt_to_range(raw_belt, floor_belt, ceiling_belt)
    return DifficultyReport(
        score=total,
        belt=bounded_belt,
        raw_belt=raw_belt,
        canonical_survives=canonical_survives,
        breakdown=contributions,
    )
