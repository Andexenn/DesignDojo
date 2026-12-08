"""Quick-reply suggestion chips derived from stage + banked requirements."""

from __future__ import annotations

from designdojo.graph.suggestions import (
    MAX_SUGGESTION_CHARS,
    SUGGESTION_LIMIT,
    suggest_replies,
)
from designdojo.models.state import (
    InterviewState,
    RequirementsState,
    ScorecardResult,
)


def _state(
    *,
    problem: str = "url-shortener",
    stage: str = "CLARIFYING",
    functional: list[str] | None = None,
    non_functional: list[str] | None = None,
    scale: list[str] | None = None,
    **kwargs: object,
) -> InterviewState:
    return InterviewState(
        problem=problem,
        stage=stage,  # type: ignore[arg-type]
        requirements=RequirementsState(
            functional=functional or [],
            nonFunctional=non_functional or [],
            scaleEstimates=scale or [],
        ),
        **kwargs,
    )


def test_clarifying_offers_bank_questions_first() -> None:
    chips = suggest_replies(_state(), "What else would you like to clarify?")

    assert chips[0] == "What's the expected write volume?"
    assert "Do short links ever expire?" in chips
    assert all("100M" not in chip and "10:1" not in chip and "200ms" not in chip for chip in chips)
    assert len(chips) <= SUGGESTION_LIMIT


def test_clarifying_switches_to_advance_once_the_gate_is_met() -> None:
    chips = suggest_replies(
        _state(
            functional=["Shorten a long URL", "Redirect a short code"],
            scale=["100M new URLs per month", "10:1 read/write"],
            non_functional=["10-year retention"],
        )
    )

    assert chips == ["Move to high-level design"]


def test_clarifying_asks_for_latency_when_only_scale_is_banked() -> None:
    chips = suggest_replies(
        _state(
            functional=["Shorten a long URL"],
            scale=["100M new URLs per month"],
        )
    )

    assert "Do short links ever expire?" in chips
    assert "Do you need custom aliases?" in chips
    # One functional item and one scale estimate do not satisfy the documented gate,
    # so the composer must not offer an advance the Moderator would refuse.
    assert "Move to high-level design" not in chips


def test_chips_follow_the_session_tuple_instead_of_hardcoded_numbers() -> None:
    """A 10M/day toll session must not be offered 'Assume 100M requests per month'."""
    chips = suggest_replies(
        _state(
            problem="vietnam-toll-network",
            scale=["10M vehicle passages/day"],
        )
    )

    joined = " ".join(chips)
    assert "100M" not in joined
    assert "vehicle" in joined.lower()
    assert any("?" in chip for chip in chips)


def test_high_level_offers_sketch_and_advance() -> None:
    chips = suggest_replies(_state(stage="HIGH_LEVEL", functional=["Shorten a URL"]))

    assert "Sketch client → gateway → service → store" in chips
    assert "Move to deep dive" in chips


def test_deep_dive_offers_specialist_mentions_and_wrap_up() -> None:
    chips = suggest_replies(_state(stage="DEEP_DIVE", turnCount=12))

    assert any(chip.startswith("@architect") or chip.startswith("@skeptic") for chip in chips)
    assert "Let's wrap up" in chips


def test_deep_dive_prioritizes_the_active_failure_scenario() -> None:
    chips = suggest_replies(_state(stage="DEEP_DIVE", turnCount=6, activeScenario="cache outage"))

    assert "Resolve the failure scenario" in chips
    assert "Let's wrap up" not in chips


def test_wrap_up_offers_the_scorecard_only_until_it_exists() -> None:
    assert suggest_replies(_state(stage="WRAP_UP")) == ["Give me my scorecard"]

    finished = _state(stage="WRAP_UP", finalScorecard=ScorecardResult(belt="green"))
    assert suggest_replies(finished) == []


def test_demo_sessions_expose_no_chips() -> None:
    assert suggest_replies(_state(demo_stage="HIGH_LEVEL")) == []


def test_chips_stay_short_and_unique() -> None:
    for stage in ("CLARIFYING", "HIGH_LEVEL", "DEEP_DIVE", "WRAP_UP"):
        chips = suggest_replies(_state(stage=stage, turnCount=4))
        assert len(chips) <= SUGGESTION_LIMIT
        assert len(set(chips)) == len(chips)
        assert all(len(chip) <= MAX_SUGGESTION_CHARS for chip in chips)
        assert all(chip.strip() == chip and chip for chip in chips)


def test_start_and_turn_responses_carry_quick_replies() -> None:
    """The engine publishes chips through state.route for start, turn and reload."""
    from designdojo.main import app
    from fastapi.testclient import TestClient

    client = TestClient(app)
    start = client.post("/interview/start", json={"problem": "url-shortener"})
    assert start.status_code == 200
    started = start.json()
    replies = started["state"]["route"]["suggested_replies"]
    assert replies and "write volume" in replies[0].lower()
    assert "100M" not in " ".join(replies)

    session_id = started["session_id"]
    turn = client.post(
        "/interview/turn",
        json={"session_id": session_id, "user_message": "the scope first"},
    )
    assert turn.status_code == 200
    replies = turn.json()["state"]["route"]["suggested_replies"]
    assert isinstance(replies, list) and replies
    assert all(isinstance(reply, str) and reply for reply in replies)
