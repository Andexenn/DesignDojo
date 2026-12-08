"""B4: requirement extraction must stop at the CLARIFYING boundary."""

from __future__ import annotations

from designdojo.graph.workers.extractor import RequirementsExtractorWorker
from designdojo.models.analysis import (
    ExtractedRequirementItem,
    ExtractedScaleQuote,
    TurnAnalysis,
)
from designdojo.models.state import InterviewState


def _analysis() -> TurnAnalysis:
    return TurnAnalysis(
        intent="normal",
        source="llm",
        functional=[ExtractedRequirementItem(label="local cache layer", quote="local cache layer")],
        non_functional=[ExtractedRequirementItem(label="2ms p99", quote="2ms p99")],
        scale_estimates=[ExtractedScaleQuote(quote="5000 QPS per gantry")],
    )


def test_apply_turn_analysis_banks_items_during_clarifying() -> None:
    worker = RequirementsExtractorWorker()
    state = InterviewState(problem="url-shortener", stage="CLARIFYING")

    updated = worker.apply_turn_analysis(
        state, "local cache layer, 2ms p99, 5000 QPS per gantry", _analysis()
    )

    assert "local cache layer" in updated.requirements.functional
    assert "2ms p99" in updated.requirements.nonFunctional
    assert "5000 QPS per gantry" in updated.requirements.scaleEstimates


def test_apply_turn_analysis_does_not_backfill_requirements_after_clarifying() -> None:
    worker = RequirementsExtractorWorker()
    message = "local cache layer, 2ms p99, 5000 QPS per gantry"

    for stage in ("HIGH_LEVEL", "DEEP_DIVE", "WRAP_UP"):
        state = InterviewState(problem="url-shortener", stage=stage)  # type: ignore[arg-type]
        updated = worker.apply_turn_analysis(state, message, _analysis())

        assert updated.requirements.functional == []
        assert updated.requirements.nonFunctional == []
        assert updated.requirements.scaleEstimates == []


def test_offline_process_is_frozen_after_clarifying() -> None:
    worker = RequirementsExtractorWorker()
    state = InterviewState(
        problem="vietnam-toll-network",
        stage="HIGH_LEVEL",
        turnCount=6,
    )

    updated = worker.process(
        state,
        "Design: gate -> local cache -> central DB -> Kafka -> billing for 10M vehicles/day.",
    )

    assert updated.requirements.functional == []
    assert updated.requirements.nonFunctional == []
    assert updated.requirements.scaleEstimates == []
