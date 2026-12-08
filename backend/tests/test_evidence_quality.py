"""Evidence quality: coverage needs assertions, bank answers keep whole figures."""

from __future__ import annotations

from designdojo.graph.analyst import _clip_bank_answer, _record_bank_disclosure_into_state
from designdojo.graph.workers.coverage_tracker import CoverageTrackerWorker
from designdojo.models.state import InterviewState


# ---------------------------------------------------------------- coverage
def test_question_does_not_cover_a_topic() -> None:
    state = InterviewState(problem="vietnam-toll-network", stage="DEEP_DIVE")
    updated = CoverageTrackerWorker().process(state, "Can we cache fees at the gate?")

    assert "caching" not in updated.coverage


def test_assertion_covers_and_keeps_the_verbatim_sentence() -> None:
    state = InterviewState(problem="vietnam-toll-network", stage="DEEP_DIVE")
    message = "We shard by gantry and cache fee lookups in Redis. That keeps p99 low."

    updated = CoverageTrackerWorker().process(state, message)

    assert updated.coverage["caching"].covered is True
    assert updated.coverage["caching"].evidence_quote.startswith("We shard by gantry")
    assert updated.coverage["sharding"].covered is True


def test_clarifying_assertions_do_not_count_as_deep_dive_coverage() -> None:
    state = InterviewState(problem="vietnam-toll-network", stage="CLARIFYING")
    updated = CoverageTrackerWorker().process(state, "We will use Redis for caching.")

    assert "caching" not in updated.coverage


# ---------------------------------------------------------- bank clipping
def test_sla_answer_keeps_the_full_number() -> None:
    state = InterviewState(problem="vietnam-toll-network", stage="CLARIFYING")
    answer = (
        "The external third-party fee calculation API SLA is capped at 2,000ms p99 "
        "during holiday traffic and can return ambiguous 504 timeouts."
    )

    _record_bank_disclosure_into_state(state, {"field": "third_party_sla", "answer": answer})

    stored = state.requirements.nonFunctional[0]
    assert "2,000ms" in stored
    assert not stored.endswith("2,")


def test_capacity_answer_is_not_cut_mid_word() -> None:
    state = InterviewState(problem="vietnam-toll-network", stage="CLARIFYING")
    answer = (
        "Peak national bridge network: 10M vehicles/day across 50 bridges (~115.7/sec avg) "
        "surging 10x during Tet (~1,157/sec peak), 200 bytes per transaction."
    )

    _record_bank_disclosure_into_state(state, {"field": "scale", "answer": answer})

    stored = state.requirements.scaleEstimates[0]
    assert stored.startswith("Peak national bridge network")
    assert "~1,157/sec peak" in stored
    assert "200 bytes" in stored
    # Short answers are stored verbatim; nothing is cut mid-word.
    assert stored == answer


def test_clip_bank_answer_prefers_word_boundaries() -> None:
    text = "a " * 150 + "2,000ms p99"

    clipped = _clip_bank_answer(text, limit=40)

    assert clipped.endswith("…")
    assert "2," not in clipped
