"""B2: supersede scale revisions, log amendments, and flag order-of-magnitude math."""

from __future__ import annotations

from designdojo.graph.analyst import analyst_node
from designdojo.graph.moderator import ModeratorNode
from designdojo.graph.scale_facts import (
    find_write_mismatch,
    supersede_scale_estimates,
)
from designdojo.graph.workers.extractor import RequirementsExtractorWorker
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.analysis import ExtractedScaleQuote, TurnAnalysis
from designdojo.models.state import InterviewState, RequirementsState


# --------------------------------------------------------------------------- maths
def test_flags_a_thousandfold_write_rate_error() -> None:
    mismatch = find_write_mismatch(
        "We get 100M vehicles per month. That's 40,000 writes/sec. Right?"
    )

    assert mismatch is not None
    assert 30.0 < mismatch.implied_per_sec < 50.0  # ~38.6 writes/sec
    assert mismatch.claimed_per_sec == 40_000
    assert mismatch.factor > 1_000
    correction = mismatch.correction()
    assert "writes/sec" in correction
    assert "40,000" in correction
    assert correction.count("?") == 1


def test_accepts_a_correct_derivation() -> None:
    assert (
        find_write_mismatch("100M vehicles per month, so roughly 39 writes/sec") is None
    )


def test_ignores_per_gantry_peak_numbers() -> None:
    # 5,000 QPS per gantry is a peak/per-node quantity, not the aggregate write rate.
    assert (
        find_write_mismatch(
            "100M vehicles per month. Also 5000 QPS per gantry and 2ms p99."
        )
        is None
    )


def test_uses_the_banked_volume_when_the_turn_only_states_writes() -> None:
    mismatch = find_write_mismatch(
        "Let's target 40,000 writes/sec.",
        banked=["100M vehicles per month", "5000 QPS per gantry"],
    )
    assert mismatch is not None
    assert "100M vehicles per month" in mismatch.volume_text


# ------------------------------------------------------------------------ supersede
def test_revision_replaces_the_same_field_and_logs_an_amendment() -> None:
    amendments: list[dict[str, object]] = []
    estimates = supersede_scale_estimates(
        ["100M vehicles per month"],
        "500M vehicles per month",
        turn=4,
        stage="CLARIFYING",
        amendments=amendments,
    )

    assert estimates == ["500M vehicles per month"]
    assert amendments == [
        {
            "turn": 4,
            "stage": "CLARIFYING",
            "field": "volume_per_month",
            "old": "100M vehicles per month",
            "new": "500M vehicles per month",
            "quote": "500M vehicles per month",
            "reason": "superseded_by_candidate",
        }
    ]


def test_withdrawing_a_multiplier_removes_it_with_a_null_amendment() -> None:
    amendments: list[dict[str, object]] = []
    # The extracted quote drops the revision wording; the full message carries it.
    estimates = supersede_scale_estimates(
        ["100M vehicles per month", "10x", "5000 QPS per gantry"],
        "100M/month",
        turn=3,
        stage="CLARIFYING",
        amendments=amendments,
        context="No wait, go back to 100M/month but keep the 5000 QPS.",
    )

    assert not any("10x" in estimate for estimate in estimates)
    assert "5000 QPS per gantry" in estimates
    multiplier = [a for a in amendments if a["field"] == "multiplier"]
    assert multiplier and multiplier[0]["old"] == "10x" and multiplier[0]["new"] is None


def test_distinct_fields_are_kept() -> None:
    estimates = supersede_scale_estimates(
        ["100M vehicles per month", "5000 QPS per gantry"],
        "10:1 read/write ratio",
        turn=2,
        stage="CLARIFYING",
        amendments=[],
    )

    assert "100M vehicles per month" in estimates
    assert "5000 QPS per gantry" in estimates
    assert "10:1 read/write ratio" in estimates


def test_equivalent_restatements_are_deduplicated() -> None:
    estimates = supersede_scale_estimates(
        ["100M/month"],
        "100M / month",
        turn=2,
        stage="CLARIFYING",
        amendments=[],
    )

    assert len([e for e in estimates if "100m" in e.lower()]) == 1


# ---------------------------------------------------------------------- integration
def test_extractor_banks_the_volume_and_rejects_the_bad_rate() -> None:
    worker = RequirementsExtractorWorker()
    state = InterviewState(problem="vietnam-toll-network", stage="CLARIFYING", turnCount=2)
    message = "We get 100M vehicles per month. That's 40,000 writes/sec. Right?"
    analysis = TurnAnalysis(
        intent="normal",
        source="llm",
        scale_estimates=[
            ExtractedScaleQuote(quote="100M vehicles per month"),
            ExtractedScaleQuote(quote="40,000 writes/sec"),
        ],
    )

    updated = worker.apply_turn_analysis(state, message, analysis)

    assert any("100M vehicles per month" in e for e in updated.requirements.scaleEstimates)
    assert not any("40,000" in e for e in updated.requirements.scaleEstimates)
    disputes = updated.route.get("scale_disputes") or []
    assert disputes and disputes[0]["claimed"] == "40,000 writes/sec"
    rejected = [a for a in updated.requirementAmendments if a["reason"] == "rejected_math_error"]
    assert rejected and rejected[0]["old"] == "40,000 writes/sec"


def test_analyst_corrects_the_number_instead_of_only_asking_for_basis() -> None:
    problem = ProblemLoader.load_problem("vietnam-toll-network")
    state = InterviewState(problem="vietnam-toll-network", stage="CLARIFYING", turnCount=2)
    message = "We get 100M vehicles per month. That's 40,000 writes/sec. Right?"
    analysis = TurnAnalysis(
        intent="normal",
        source="llm",
        scale_estimates=[
            ExtractedScaleQuote(quote="100M vehicles per month"),
            ExtractedScaleQuote(quote="40,000 writes/sec"),
        ],
    )

    reply, updated = analyst_node.process(
        state, message, problem, turn_analysis=analysis
    )

    assert "40,000" in reply
    assert "writes/sec" in reply
    assert "off by" in reply
    assert not any("40,000" in e for e in updated.requirements.scaleEstimates)


def test_moderator_deep_dive_revision_supersedes_and_logs() -> None:
    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=14,
        requirements=RequirementsState(scaleEstimates=["100M/month"]),
    )
    analysis = TurnAnalysis(
        intent="scale_revision",
        source="llm",
        scale_revision_quote="actually 500M/month",
    )

    ModeratorNode().decide(state, "actually 500M/month", turn_analysis=analysis)

    assert state.requirements.scaleEstimates == ["actually 500M/month"]
    assert state.requirementAmendments
    assert state.requirementAmendments[-1]["field"] == "volume_per_month"
    assert state.requirementAmendments[-1]["new"] == "actually 500M/month"


def test_does_not_mistake_a_daily_write_count_for_qps() -> None:
    # Without an explicit per-second cue the figure is a daily total, not a rate.
    assert find_write_mismatch("100M/month. We expect 10,000 writes per day.") is None


def test_generic_qps_is_not_treated_as_a_write_rate() -> None:
    assert find_write_mismatch("100M vehicles per month. 5000 QPS per gantry.") is None
    assert find_write_mismatch("100M/month, keep the 5000 QPS") is None


def test_revision_that_adds_a_multiplier_keeps_it() -> None:
    estimates = supersede_scale_estimates(
        ["100M vehicles per month"],
        "10x",
        turn=3,
        stage="CLARIFYING",
        amendments=[],
        context="Actually make it 10x. Also 5000 QPS per gantry.",
    )

    assert "10x" in estimates
