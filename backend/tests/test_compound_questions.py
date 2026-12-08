"""Compound clarifying questions: answer every banked field, defer the rest."""

from __future__ import annotations

from designdojo.graph.analyst import _format_bank_disclosure_reply
from designdojo.graph.workers.extractor import RequirementsExtractorWorker
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.analysis import TurnAnalysis


def _resolve(topics: list[str]):
    problem = ProblemLoader.load_problem("vietnam-toll-network")
    analysis = TurnAnalysis(
        intent="normal",
        source="llm",
        clarification_topics=topics,
    )
    return RequirementsExtractorWorker().resolve_bank_from_analysis(
        analysis,
        "Can billing retries be async, and what about balance consistency?",
        problem,
        stage="CLARIFYING",
    )


def test_two_bank_fields_are_answered_together() -> None:
    skill, data = _resolve(["scale", "third_party_sla"])

    assert skill == "answer_from_bank"
    assert data is not None
    answer = str(data["answer"])
    assert "10M vehicle passages/day" in answer
    assert "2,000ms" in answer


def test_out_of_bank_part_is_deferred_not_dropped() -> None:
    skill, data = _resolve(["retry_and_billing", "out_of_bank"])

    assert skill == "answer_from_bank"
    assert data is not None and data.get("deferred") is True
    answer = str(data["answer"]).lower()
    assert "idempotent" in answer or "double charge" in answer

    reply = _format_bank_disclosure_reply(data)
    assert "deep-dive material" in reply
    assert reply.count("?") == 1


def test_bank_only_answer_has_no_defer_note() -> None:
    _, data = _resolve(["scale"])
    assert data is not None and not data.get("deferred")

    reply = _format_bank_disclosure_reply(data)
    assert "deep-dive material" not in reply
