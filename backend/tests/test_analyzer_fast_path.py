"""Tests for the deterministic trivial-turn fast path in `TurnAnalyzerWorker`.

On CPU-hosted models a Slot-3 call costs ~7.5 tokens/s of decode, so classifying
"hi" took ~10 s. These tests lock in two things: contentless turns make zero LLM
calls, and anything carrying design content still reaches the LLM unchanged.
"""

from __future__ import annotations

import json

import pytest
from designdojo.config import settings
from designdojo.constants.guardrails import is_trivial_social_turn
from designdojo.graph.workers.offline_analyzer import analyze_turn_offline
from designdojo.graph.workers.turn_analyzer import TurnAnalyzerWorker
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import InterviewState


class _CapturingStubLLM:
    """Counts calls and returns a deterministic analyzer JSON payload."""

    def __init__(self) -> None:
        self.payload = {
            "intent": "normal",
            "speaker_domain": "analyst",
            "clarification_topics": [],
            "scale_estimates": [],
            "functional": [],
            "non_functional": [],
            "rubric_evidence": [],
            "conflicts": [],
            "scale_revision_quote": "",
        }
        self.provider = "openai"
        self.calls = 0

    def generate(self, *args, **kwargs):
        self.calls += 1
        return type(
            "Resp",
            (),
            {
                "content": json.dumps(self.payload),
                "model": "stub-model",
                "provider": self.provider,
                "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
            },
        )()


def _state() -> InterviewState:
    return InterviewState(problem="url-shortener", stage="CLARIFYING")


def _worker_with_stub() -> tuple[TurnAnalyzerWorker, _CapturingStubLLM]:
    worker = TurnAnalyzerWorker()
    stub = _CapturingStubLLM()
    worker.llm = stub
    return worker, stub


@pytest.mark.parametrize(
    "message",
    ["hi", "Hi!", "  hello  ", "thanks", "thank you", "ok", "Okay!", "chào", "cảm ơn", "👍", "..."],
)
def test_trivial_social_turns_are_detected(message: str) -> None:
    assert is_trivial_social_turn(message) is True


@pytest.mark.parametrize(
    "message",
    [
        "use redis",
        "hi there",
        "ok?",
        "100m",
        "yes, use redis",
        "sql",
        "What database?",
        "idk",
        "shard by user id",
    ],
)
def test_content_bearing_turns_are_not_trivial(message: str) -> None:
    assert is_trivial_social_turn(message) is False


def test_greeting_makes_zero_llm_calls_and_is_marked_fast_path() -> None:
    worker, stub = _worker_with_stub()

    analysis = worker.analyze(_state(), "hi", ProblemLoader.load_problem("url-shortener"))

    assert stub.calls == 0
    assert analysis.source == "offline"
    assert analysis.model == "fast-path:trivial"


def test_fast_path_reuses_the_deterministic_offline_analysis() -> None:
    state = _state()
    problem = ProblemLoader.load_problem("url-shortener")
    worker, _ = _worker_with_stub()

    fast = worker.analyze(state, "thanks", problem)
    expected = analyze_turn_offline(state, "thanks", problem)

    assert fast.intent == expected.intent
    assert fast.speaker_domain == expected.speaker_domain
    assert fast.clarification_topics == expected.clarification_topics


@pytest.mark.parametrize("message", ["use redis", "ok?", "100m"])
def test_content_bearing_short_turns_still_reach_the_llm(message: str) -> None:
    worker, stub = _worker_with_stub()

    analysis = worker.analyze(_state(), message, ProblemLoader.load_problem("url-shortener"))

    assert stub.calls == 1
    assert analysis.source == "llm"


def test_fast_path_can_be_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "analyzer_trivial_fast_path", False)
    worker, stub = _worker_with_stub()

    analysis = worker.analyze(_state(), "hi", ProblemLoader.load_problem("url-shortener"))

    assert stub.calls == 1
    assert analysis.source == "llm"


def test_topic_pick_is_not_promoted_to_a_stage_advance() -> None:
    """A bare topic choice ("the scope first") must stay a normal clarifying turn."""
    worker, stub = _worker_with_stub()
    stub.payload["intent"] = "advance_stage"

    analysis = worker.analyze(
        _state(), "the scope first", ProblemLoader.load_problem("url-shortener")
    )

    assert stub.calls == 1
    assert analysis.intent == "normal"


def test_explicit_move_request_still_advances() -> None:
    worker, stub = _worker_with_stub()
    stub.payload["intent"] = "advance_stage"

    analysis = worker.analyze(
        _state(),
        "let's move to high-level design",
        ProblemLoader.load_problem("url-shortener"),
    )

    assert analysis.intent == "advance_stage"
