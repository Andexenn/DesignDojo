"""Layer-3 session parameterization, code-computed difficulty, and belt-range sampler.

Belts attach to sessions (brief + parameter tuple), never arbitrarily to briefs.
Each brief carries a structural [floor, ceiling] belt range, its canonical
textbook architecture, and parameter tuples that either allow the canonical
architecture to survive or deliberately break it.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from designdojo.constants.interview import (
    BELT_ORDER,
    BELT_RANK,
    BELT_SCORE_THRESHOLDS,
    DEFAULT_DIFFICULTY_WEIGHTS,
)
from designdojo.loaders.bank_math import (
    DifficultyReport,
    clamp_belt_to_range,
    compute_difficulty_score,
    derive_brief_labels,
    derive_scale_facts,
    derive_scale_metrics,
    extract_parameter_tuples,
    get_brief_belt_range,
    get_problem_template_id,
    resolve_frozen_bank,
)
from designdojo.loaders.problem_loader import ProblemLoader

__all__ = [
    "BELT_ORDER",
    "BELT_RANK",
    "BELT_SCORE_THRESHOLDS",
    "DEFAULT_DIFFICULTY_WEIGHTS",
    "DifficultyReport",
    "SampledSession",
    "SessionSampler",
    "clamp_belt_to_range",
    "compute_difficulty_score",
    "derive_brief_labels",
    "derive_scale_facts",
    "derive_scale_metrics",
    "get_brief_belt_range",
    "get_problem_template_id",
    "resolve_frozen_bank",
    "session_sampler",
    "verify_preset_calibration",
]


@dataclass(frozen=True)
class SampledSession:
    problem_id: str
    problem_data: dict[str, Any]
    target_belt: str
    floor_belt: str
    ceiling_belt: str
    difficulty_report: DifficultyReport
    params: dict[str, Any]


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
        recent_tuples: list[str] | None = None,
        seed: str | int | None = None,
    ) -> SampledSession:
        """Selects an eligible brief & parameter tuple hitting the requested session belt.

        With no ``seed`` and no ``recent_tuples`` the choice is the historical
        deterministic one (highest surviving score at the belt). Passing a ``seed``
        makes the choice stable for that seed, and ``recent_tuples`` rotates the pool
        so a candidate does not meet the same tuple twice in a row. When the pool is
        exhausted the rotation resets instead of excluding tuples forever.
        """
        recent = set(recent_problems or [])
        norm_target = target_belt.lower().strip() if target_belt else None
        if norm_target and norm_target not in BELT_RANK:
            norm_target = None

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

        raw_tuples = extract_parameter_tuples(pdata)
        candidates: list[tuple[str, dict[str, Any], DifficultyReport]] = []
        for idx, raw_params in enumerate(raw_tuples):
            tuple_id = str(raw_params.get("tuple_id") or f"{chosen_id}-tuple-{idx}")
            report = compute_difficulty_score(raw_params, floor_b, ceil_b)
            candidates.append((tuple_id, raw_params, report))

        if candidates:
            exact = [c for c in candidates if c[2].belt == effective_belt]
            if not exact:
                target_rank = BELT_RANK[effective_belt]
                candidates.sort(key=lambda item: abs(BELT_RANK[item[2].belt] - target_rank))
                pool_c = [candidates[0]]
            else:
                pool_c = exact

            pool_c.sort(
                key=lambda item: (
                    0 if not item[2].canonical_survives else 1,
                    -item[2].score,
                )
            )
            seen_tuples = {str(t).strip() for t in (recent_tuples or []) if str(t).strip()}
            fresh = [c for c in pool_c if c[0] not in seen_tuples]
            selection_pool = fresh or pool_c
            if seed is None:
                tuple_id, chosen_params, report = selection_pool[0]
            else:
                rng = random.Random(f"{seed}:{chosen_id}:{effective_belt}")
                tuple_id, chosen_params, report = rng.choice(selection_pool)
            resolved_bank, resolved_seed = resolve_frozen_bank(pdata, chosen_params)
            derived_metrics = (
                derive_scale_metrics(chosen_params["scale_input"])
                if chosen_params.get("scale_input")
                else {}
            )
            derived_facts = derive_scale_facts(pdata, chosen_params)
            final_params = {
                **chosen_params,
                "template_id": get_problem_template_id(pdata, chosen_id),
                "preset": tuple_id,
                "tuple_id": tuple_id,
                "computed_belt": report.belt,
                "derived_scale_metrics": derived_metrics,
                "derived_scale_facts": derived_facts,
                "resolved_clarification_bank": resolved_bank,
                "resolved_seed_requirements": resolved_seed,
            }
        else:
            final_params = {
                "template_id": get_problem_template_id(pdata, chosen_id),
                "preset": effective_belt,
                "tuple_id": effective_belt,
                "computed_belt": effective_belt,
                "canonical_architecture_survives": True,
                "num_stakeholders": 1,
                "num_completeness_categories": len(pdata.get("common_pitfalls", [])) or 3,
                "architectural_thresholds_crossed": max(0, BELT_RANK[effective_belt]),
                "consistency_collisions": [],
                "clarification_overrides": {},
            }
            resolved_bank, resolved_seed = resolve_frozen_bank(pdata, final_params)
            final_params["resolved_clarification_bank"] = resolved_bank
            final_params["resolved_seed_requirements"] = resolved_seed
            final_params["derived_scale_metrics"] = {}
            final_params["derived_scale_facts"] = []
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
    """Checks every parameter tuple's computed belt matches calibrated expectation."""
    mismatches: list[dict[str, Any]] = []
    checked = 0
    for pid in ProblemLoader.list_problems():
        pdata = ProblemLoader.load_problem(pid)
        floor_b, ceil_b = get_brief_belt_range(pdata)
        for idx, raw_params in enumerate(extract_parameter_tuples(pdata)):
            checked += 1
            tuple_id = str(raw_params.get("tuple_id") or f"{pid}-tuple-{idx}")
            expected_belt = raw_params.get("calibrated_belt")
            report = compute_difficulty_score(raw_params, floor_b, ceil_b)
            if expected_belt and report.belt != expected_belt:
                mismatches.append(
                    {
                        "problem": pid,
                        "tuple_id": tuple_id,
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
