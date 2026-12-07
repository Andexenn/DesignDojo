"""Canonical interview progression, belt calibration, scoring weights, and tool policies."""

from __future__ import annotations

AGENT_IDS: tuple[str, ...] = (
    "moderator",
    "analyst",
    "architect",
    "skeptic",
    "hiring_manager",
)

STAGE_ORDER: tuple[str, ...] = ("CLARIFYING", "HIGH_LEVEL", "DEEP_DIVE", "WRAP_UP")

NEXT_STAGE_MAP: dict[str, str] = {
    "CLARIFYING": "HIGH_LEVEL",
    "HIGH_LEVEL": "DEEP_DIVE",
    "DEEP_DIVE": "WRAP_UP",
}

DEFAULT_SPEAKING_TURNS: dict[str, int] = {agent: 0 for agent in AGENT_IDS}


def make_speaking_turns(initial_speaker: str | None = "analyst") -> dict[str, int]:
    """Builds a fresh speaking-turn counter map initialized cleanly for session start."""
    counts = dict(DEFAULT_SPEAKING_TURNS)
    if initial_speaker and initial_speaker in counts:
        counts[initial_speaker] = 1
    return counts


# Canonical 5-belt progression scale
BELT_ORDER: tuple[str, ...] = ("white", "yellow", "green", "blue", "black")
BELT_RANK: dict[str, int] = {belt: idx for idx, belt in enumerate(BELT_ORDER)}

# 100-point rubric score -> earned belt thresholds (checked high -> low)
BELT_NUMERIC_SCORE_BANDS: tuple[tuple[str, int], ...] = (
    ("black", 95),
    ("blue", 85),
    ("green", 75),
    ("yellow", 60),
    ("white", 0),
)

# C9 weighted scoring rubric dimensions
RUBRIC_WEIGHTS: dict[str, int] = {
    "requirements_gathering": 20,
    "data_modeling": 25,
    "scalability_reasoning": 30,
    "trade_off_articulation": 25,
}

# Human-readable display names for rubric dimensions (Title Case, hyphenated compounds)
RUBRIC_DIMENSION_LABELS: dict[str, str] = {
    "requirements_gathering": "Requirements Gathering",
    "data_modeling": "Data Modeling",
    "scalability_reasoning": "Scalability Reasoning",
    "trade_off_articulation": "Trade-Off Articulation",
}


def rubric_dimension_label(dim: str) -> str:
    """Renders a rubric dimension key as a human-readable Title Case label."""
    return RUBRIC_DIMENSION_LABELS.get(dim, dim.replace("_", " ").title())


# Layer-3 session difficulty function weights & belt score cutoffs
DEFAULT_DIFFICULTY_WEIGHTS: dict[str, float] = {
    "w1_collisions": 1.0,
    "w2_completeness": 0.5,
    "w3_assumed_ticks": 1.0,
    "w4_arch_thresholds": 1.5,
    "w5_stakeholders": 1.0,
    "w6_dual_consistency": 1.0,
    "w7_canonical_broken": 1.0,
}

BELT_SCORE_THRESHOLDS: tuple[tuple[str, float], ...] = (
    ("black", 18.0),
    ("blue", 13.5),
    ("green", 9.0),
    ("yellow", 5.0),
    ("white", 0.0),
)

# Pure, deterministic tools whose outputs can be cleared when stale and recomputed on demand
REFETCHABLE_TOOLS: frozenset[str] = frozenset(
    {
        "stage_gate_status",
        "estimate_qps",
        "get_canon_pitfalls",
        "simulate_load",
        "get_consistency_reference",
        "get_scale_facts",
        "get_failure_catalog",
    }
)

# Ledger / state-transition records whose outputs must stay intact
NON_REFETCHABLE_TOOLS: frozenset[str] = frozenset(
    {
        "advance_stage",
        "calculate_score",
    }
)
