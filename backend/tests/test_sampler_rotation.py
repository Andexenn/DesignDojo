"""Rotation sampling (issue #44): seed stability, repeat avoidance, exhaustion reset."""

from __future__ import annotations

import copy

import pytest
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.loaders.session_sampler import SessionSampler

PROBLEM_ID = "synthetic-rotation"


def _tuple(tuple_id: str, collision_text: str) -> dict:
    return {
        "tuple_id": tuple_id,
        "calibrated_belt": "green",
        "num_consistency_collisions": 1,
        "consistency_collisions": [
            {
                "id": "C-1",
                "req_a": collision_text,
                "req_b": "p99 latency budget",
                "tension": "the read path cannot hold the budget without precomputation",
            }
        ],
        "num_completeness_categories": 4,
        "num_assumed_basis_ticks_expected": 1,
        "architectural_thresholds_crossed": 2,
        "num_stakeholders": 2,
        "realtime_and_eventual_both_required": False,
        "canonical_architecture_survives": True,
        "breaking_reasons": [],
        "scale_input": {
            "posts_per_day": 5000000,
            "read_write_ratio": 30.0,
            "record_bytes": 250,
            "retention_years": 3,
            "peak_factor": 3.0,
        },
        "clarification_overrides": {},
    }


SYNTHETIC_BRIEF = {
    "id": PROBLEM_ID,
    "title": "Synthetic Rotation Kata",
    "belt_range": {"floor": "yellow", "ceiling": "black"},
    "prompt": "Design the synthetic rotation system.",
    "seed_requirements": {"scale": "scoped per tuple", "consistency": "eventual"},
    "clarification_bank": [],
    "structural_metadata": {
        "template_id": "news_feed",
        "canonical_architecture": "LB -> API -> fan-out -> cache -> DB",
        "stakeholders": 2,
        "parameter_tuples": [
            _tuple("rot_green_a", "read-time merge of every followee timeline"),
            _tuple("rot_green_b", "cold cache storm after a deploy evicts every timeline"),
            _tuple("rot_green_c", "deleted post must vanish from every cached timeline"),
        ],
    },
}


@pytest.fixture()
def synthetic_brief(monkeypatch: pytest.MonkeyPatch) -> None:
    data = copy.deepcopy(SYNTHETIC_BRIEF)
    monkeypatch.setattr(
        ProblemLoader,
        "load_problem",
        staticmethod(lambda problem_id: copy.deepcopy(data)),
    )


def test_default_selection_stays_deterministic(synthetic_brief: None) -> None:
    sampler = SessionSampler()
    first = sampler.sample_session(problem_id=PROBLEM_ID, target_belt="green")
    second = sampler.sample_session(problem_id=PROBLEM_ID, target_belt="green")
    assert first.params["tuple_id"] == second.params["tuple_id"]
    assert first.params["tuple_id"] == "rot_green_a"


def test_seed_returns_a_stable_choice(synthetic_brief: None) -> None:
    sampler = SessionSampler()
    choices = {
        sampler.sample_session(
            problem_id=PROBLEM_ID, target_belt="green", seed="candidate-17"
        ).params["tuple_id"]
        for _ in range(5)
    }
    assert len(choices) == 1
    assert choices.pop() in {"rot_green_a", "rot_green_b", "rot_green_c"}


def test_recent_tuples_are_avoided(synthetic_brief: None) -> None:
    sampler = SessionSampler()
    sampled = sampler.sample_session(
        problem_id=PROBLEM_ID,
        target_belt="green",
        recent_tuples=["rot_green_a"],
    )
    assert sampled.params["tuple_id"] == "rot_green_b"


def test_rotation_skips_every_seen_tuple(synthetic_brief: None) -> None:
    sampler = SessionSampler()
    sampled = sampler.sample_session(
        problem_id=PROBLEM_ID,
        target_belt="green",
        recent_tuples=["rot_green_a", "rot_green_b"],
        seed="fresh",
    )
    assert sampled.params["tuple_id"] == "rot_green_c"


def test_exhausted_pool_resets_instead_of_excluding(synthetic_brief: None) -> None:
    sampler = SessionSampler()
    all_ids = ["rot_green_a", "rot_green_b", "rot_green_c"]
    sampled = sampler.sample_session(
        problem_id=PROBLEM_ID,
        target_belt="green",
        recent_tuples=all_ids,
    )
    assert sampled.params["tuple_id"] in all_ids


def test_seed_and_history_together_are_stable(synthetic_brief: None) -> None:
    sampler = SessionSampler()
    kwargs = {
        "problem_id": PROBLEM_ID,
        "target_belt": "green",
        "recent_tuples": ["rot_green_a"],
        "seed": "session-9",
    }
    first = sampler.sample_session(**kwargs).params["tuple_id"]
    second = sampler.sample_session(**kwargs).params["tuple_id"]
    assert first == second
    assert first in {"rot_green_b", "rot_green_c"}


def test_unknown_recent_ids_do_not_disturb_the_pool(synthetic_brief: None) -> None:
    sampler = SessionSampler()
    sampled = sampler.sample_session(
        problem_id=PROBLEM_ID,
        target_belt="green",
        recent_tuples=["from-another-brief"],
    )
    assert sampled.params["tuple_id"] == "rot_green_a"
