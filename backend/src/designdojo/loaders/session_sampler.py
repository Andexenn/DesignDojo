"""Layer-3 session parameterization, code-computed difficulty, and belt-range sampler.

Belts attach to sessions (brief + parameter tuple), never arbitrarily to briefs.
Each brief carries a structural [floor, ceiling] belt range, its canonical
textbook architecture, and parameter presets that either allow the canonical
architecture to survive or deliberately break it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from designdojo.constants.interview import (
    BELT_ORDER,
    BELT_RANK,
    BELT_SCORE_THRESHOLDS,
    DEFAULT_DIFFICULTY_WEIGHTS,
)
from designdojo.loaders.problem_loader import ProblemLoader


@dataclass(frozen=True)
class DifficultyReport:
    score: float
    belt: str
    raw_belt: str
    canonical_survives: bool
    breakdown: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class SampledSession:
    problem_id: str
    problem_data: dict[str, Any]
    target_belt: str
    floor_belt: str
    ceiling_belt: str
    difficulty_report: DifficultyReport
    params: dict[str, Any]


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


def clamp_belt_to_range(belt: str, floor_belt: str, ceiling_belt: str) -> str:
    """Clamps a belt cleanly into [floor_belt, ceiling_belt]."""
    norm = belt.lower().strip()
    if norm not in BELT_RANK:
        norm = floor_belt
    rank = BELT_RANK[norm]
    rank = max(BELT_RANK[floor_belt], min(BELT_RANK[ceiling_belt], rank))
    return BELT_ORDER[rank]


def compute_difficulty_score(
    params: dict[str, Any],
    floor_belt: str = "white",
    ceiling_belt: str = "black",
    weights: dict[str, float] | None = None,
) -> DifficultyReport:
    """Layer-3 code-computed difficulty(session) function (zero LLM judgment).

    Formula:
        w1 * num_consistency_collisions
      + w2 * num_completeness_categories
      + w3 * num_assumed_basis_ticks_expected
      + w4 * architectural_thresholds_crossed
      + w5 * num_stakeholders
      + w6 * (2 if realtime_and_eventual_both_required else 0)
      + w7 * (0 if canonical_architecture_survives else 3)
    """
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


class SessionSampler:
    """Samples (brief, parameter_tuple) pairs matching a requested session belt."""

    def list_eligible_briefs(self, target_belt: str) -> list[str]:
        """Step 1: Filter the brief library to briefs whose [floor, ceiling] includes belt."""
        norm_belt = target_belt.lower().strip()
        if norm_belt not in BELT_RANK:
            return ProblemLoader.list_problems()

        target_rank = BELT_RANK[norm_belt]
        eligible: list[str] = []
        for pid in ProblemLoader.list_problems():
            pdata = ProblemLoader.load_problem(pid)
            floor_b, ceil_b = get_brief_belt_range(pdata)
            if BELT_RANK[floor_b] <= target_rank <= BELT_RANK[ceil_b]:
                eligible.append(pid)
        return eligible

    def sample_session(
        self,
        problem_id: str | None = None,
        target_belt: str | None = None,
        recent_problems: list[str] | None = None,
    ) -> SampledSession:
        """Selects an eligible brief & parameter tuple hitting the requested session belt."""
        recent = set(recent_problems or [])
        norm_target = target_belt.lower().strip() if target_belt else None
        if norm_target and norm_target not in BELT_RANK:
            norm_target = None

        # Step 1: Choose problem brief
        if problem_id:
            pdata = ProblemLoader.load_problem(problem_id)
            chosen_id = problem_id
            floor_b, ceil_b = get_brief_belt_range(pdata)
            effective_belt = (
                clamp_belt_to_range(norm_target, floor_b, ceil_b)
                if norm_target
                else ceil_b
            )
        else:
            effective_belt = norm_target or "green"
            eligible = self.list_eligible_briefs(effective_belt)
            if not eligible:
                eligible = ProblemLoader.list_problems()
            fresh = [p for p in eligible if p not in recent]
            pool = fresh or eligible

            # Bias toward problems whose ceiling sits closest to requested belt for progression
            target_rank = BELT_RANK[effective_belt]

            def _brief_rank_key(pid: str) -> tuple[int, int, str]:
                p_meta = ProblemLoader.load_problem(pid)
                p_floor, p_ceil = get_brief_belt_range(p_meta)
                ceil_distance = abs(BELT_RANK[p_ceil] - target_rank)
                range_span = BELT_RANK[p_ceil] - BELT_RANK[p_floor]
                return (ceil_distance, range_span, pid)

            chosen_id = min(pool, key=_brief_rank_key)
            pdata = ProblemLoader.load_problem(chosen_id)
            floor_b, ceil_b = get_brief_belt_range(pdata)
            effective_belt = clamp_belt_to_range(effective_belt, floor_b, ceil_b)

        # Step 2 & 3: Evaluate parameter candidates and prefer canonical-subversion tuples
        struct_meta = pdata.get("structural_metadata", {})
        presets: dict[str, dict[str, Any]] = struct_meta.get("parameter_presets", {})

        candidates: list[tuple[str, dict[str, Any], DifficultyReport]] = []
        for preset_name, raw_params in presets.items():
            report = compute_difficulty_score(raw_params, floor_b, ceil_b)
            candidates.append((preset_name, raw_params, report))

        if candidates:
            # Prefer presets whose computed belt matches effective_belt
            exact = [c for c in candidates if c[2].belt == effective_belt]
            if not exact:
                # Fall back to named preset or closest difficulty score to target rank
                named = [c for c in candidates if c[0] == effective_belt]
                pool_c = named or candidates
            else:
                pool_c = exact

            # Step 3: Prefer tuples that subvert canonical textbook architecture when available
            pool_c.sort(
                key=lambda item: (
                    0 if not item[2].canonical_survives else 1,
                    -item[2].score,
                )
            )
            preset_name, chosen_params, report = pool_c[0]
            final_params = {**chosen_params, "preset": preset_name}
        else:
            # Minimal fallback if a custom problem lacks structural_metadata
            final_params = {
                "preset": effective_belt,
                "canonical_architecture_survives": True,
                "num_stakeholders": 1,
                "num_completeness_categories": len(pdata.get("common_pitfalls", [])) or 3,
                "architectural_thresholds_crossed": max(0, BELT_RANK[effective_belt]),
                "clarification_overrides": {},
            }
            report = compute_difficulty_score(final_params, floor_b, ceil_b)

        return SampledSession(
            problem_id=chosen_id,
            problem_data=pdata,
            target_belt=effective_belt,
            floor_belt=floor_b,
            ceiling_belt=ceil_b,
            difficulty_report=report,
            params=final_params,
        )


def verify_preset_calibration() -> dict[str, Any]:
    """Checks that every brief preset's computed belt matches its labeled preset tier."""
    mismatches: list[dict[str, Any]] = []
    checked = 0
    for pid in ProblemLoader.list_problems():
        pdata = ProblemLoader.load_problem(pid)
        floor_b, ceil_b = get_brief_belt_range(pdata)
        presets = pdata.get("structural_metadata", {}).get("parameter_presets", {})
        for expected_belt, params in presets.items():
            checked += 1
            report = compute_difficulty_score(params, floor_b, ceil_b)
            if report.belt != expected_belt:
                mismatches.append(
                    {
                        "problem": pid,
                        "expected_belt": expected_belt,
                        "computed_belt": report.belt,
                        "score": report.score,
                    }
                )
    return {
        "checked_presets": checked,
        "mismatches": mismatches,
        "calibrated": len(mismatches) == 0,
    }


session_sampler = SessionSampler()
