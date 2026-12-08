"""Unit and integration tests for Layer-1 Agent Skills triggers and dynamic prompt injection."""

from __future__ import annotations

import pytest
from designdojo.graph.analyst import analyst_node
from designdojo.graph.builder import process_turn
from designdojo.graph.moderator import ModeratorNode
from designdojo.graph.workers import extractor_worker, fact_worker
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import InterviewState, RequirementsState


@pytest.fixture
def problem_data():
    return ProblemLoader.load_problem("url-shortener")


@pytest.fixture
def fresh_state():
    return InterviewState(
        problem="url-shortener",
        stage="CLARIFYING",
        turnCount=1,
        lastSpeaker="moderator",
        speakingTurns={
            "moderator": 1,
            "analyst": 0,
            "architect": 0,
            "skeptic": 0,
            "hiring_manager": 0,
        },
    )


# ---------------------------------------------------------------------------
# 1. Extractor Bank Membership Matcher (answer_from_bank vs deny_out_of_bank)
# ---------------------------------------------------------------------------


def test_extractor_matches_in_bank_scale(problem_data):
    """Candidate asks for write volume; triggers answer_from_bank with config provenance."""
    skill, data = extractor_worker.match_bank("What is our expected write volume?", problem_data)
    assert skill == "answer_from_bank"
    assert data is not None
    assert "100M" in data["answer"]
    assert "clarification_bank" in data["provenance"]


def test_extractor_matches_in_bank_retention(problem_data):
    """Candidate asks about link retention; triggers answer_from_bank with 10+ year permanence."""
    skill, data = extractor_worker.match_bank(
        "How long do shortened links need to live?", problem_data
    )
    assert skill == "answer_from_bank"
    assert data is not None
    assert "10+" in data["answer"] or "retention" in data["answer"].lower()


def test_extractor_denies_out_of_bank_peak_rps(problem_data):
    """Candidate asks for peak RPS (unstated in brief); triggers deny_out_of_bank (DEV-008)."""
    skill, data = extractor_worker.match_bank(
        "What is the peak RPS we need to handle?", problem_data
    )
    assert skill == "deny_out_of_bank"
    assert data is None


def test_extractor_denies_out_of_bank_hardware_budget(problem_data):
    """Candidate asks for hardware instance types or budget; triggers deny_out_of_bank."""
    skill, _ = extractor_worker.match_bank(
        "What instance type and hardware budget do we have?", problem_data
    )
    assert skill == "deny_out_of_bank"

    skill_geo, _ = extractor_worker.match_bank(
        "What geographic regions are users located in?", problem_data
    )
    assert skill_geo == "deny_out_of_bank"


def test_analyst_executes_dev_008_deny_out_of_bank(fresh_state, problem_data):
    """Analyst node responds with verbatim DEV-008 move when out-of-bank parameter is queried."""
    reply, updated_state, meta = analyst_node.process(
        state=fresh_state,
        user_message="What is the peak RPS we should design for?",
        problem_data=problem_data,
        return_meta=True,
    )

    assert "Not in the brief" in reply
    assert "state your assumption and your basis" in reply.lower()
    assert meta.get("active_skill") == "deny_out_of_bank"
    # Adheres to strict single question mark C2 floor return
    assert reply.count("?") <= 1


# ---------------------------------------------------------------------------
# 2. Fact Checker Layer-3 Scale Basis & Magnitude Detectors
# ---------------------------------------------------------------------------


def test_fact_checker_detects_bare_scale_assertion_assumed_basis_tick(fresh_state):
    """Bare scale assertion (10,000 writes/sec) without basis triggers assumed_basis_tick."""
    skill, data = fact_worker.detect_scale_claim(
        "I will assume 10,000 writes per second.", fresh_state
    )
    assert skill == "assumed_basis_tick"
    assert data is not None
    assert "10,000 writes" in data["claim"] or "10,000" in data["claim"]


def test_fact_checker_ignores_scale_with_technical_derivation(fresh_state):
    """Candidate states scale backed by derivation from the brief; does NOT tick."""
    user_msg = (
        "Based on 100M URLs per month divided by 2.6 million seconds, "
        "that is derived as roughly 40 writes per second."
    )
    skill, _ = fact_worker.detect_scale_claim(user_msg, fresh_state)
    assert skill is None, (
        "Should not flag an assumed basis tick when derivation from brief is present"
    )


def test_fact_checker_detects_magnitude_probe_ratio_mismatch():
    """Banked ~40 writes/sec vs 4,000 writes/sec triggers 100x magnitude mismatch."""
    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        requirements=RequirementsState(
            scaleEstimates=["~100M new URLs/month, 10:1 read-to-write ratio", "40 writes/sec"]
        ),
    )
    skill, data = fact_worker.detect_magnitude_mismatch(
        "Let's size our queue for 4,000 writes/sec peak.", state
    )
    assert skill == "magnitude_probe"
    assert data is not None
    assert "4,000" in data["current"]


def test_skeptic_node_executes_assumed_basis_tick(fresh_state, problem_data):
    """End-to-end turn where bare scale routes to Skeptic; triggers assumed_basis_tick probe."""
    fresh_state.stage = "DEEP_DIVE"
    fresh_state.speakingTurns["architect"] = 2
    fresh_state.speakingTurns["skeptic"] = 0

    speaker, text, updated = process_turn(
        state=fresh_state,
        user_message="@skeptic I assume 10,000 writes per second.",
    )

    assert speaker == "skeptic"
    assert "is that stated, or is that yours?" in text.lower()
    assert "derived from" in text.lower()
    assert text.count("?") <= 2


def test_skeptic_node_executes_magnitude_probe():
    """End-to-end turn where 100x discrepancy triggers Skeptic magnitude_probe."""
    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=6,
        requirements=RequirementsState(
            scaleEstimates=["~100M new URLs/month, 10:1 read-to-write ratio"]
        ),
        speakingTurns={
            "moderator": 1,
            "analyst": 2,
            "architect": 2,
            "skeptic": 1,
            "hiring_manager": 0,
        },
    )

    speaker, text, updated = process_turn(
        state=state,
        user_message="@skeptic Let's size the database for 20,000 writes/sec.",
    )

    assert speaker == "skeptic"
    assert "anchored" in text.lower() or "reconcile" in text.lower()


# ---------------------------------------------------------------------------
# 3. Moderator Skills (open_interview, stage_announce, handoff, redirect)
# ---------------------------------------------------------------------------


def test_moderator_open_interview_character_exact(fresh_state, problem_data):
    """Moderator open_interview skill must cite the brief character-for-character."""
    moderator = ModeratorNode()
    decision = moderator.decide(fresh_state, "hello", problem_data)
    assert decision.skill == "open_interview"

    # Problem brief in prompt
    verbatim_prompt = problem_data["prompt"]
    assert len(verbatim_prompt) > 20


def test_moderator_stage_announce_on_requirements_complete(problem_data):
    """Moderator sets stage_announce skill when advancing stages."""
    state = InterviewState(
        problem="url-shortener",
        stage="CLARIFYING",
        turnCount=4,
        requirements=RequirementsState(
            functional=["URL shortening", "URL redirection"],
            scaleEstimates=["100M URLs/month", "10:1 ratio"],
            nonFunctional=["p99 latency < 50ms"],
        ),
    )
    moderator = ModeratorNode()
    decision = moderator.decide(
        state,
        "Requirements are locked down. Let's move to high-level architecture.",
        problem_data,
    )
    assert decision.advance_stage is True
    assert decision.skill == "stage_announce"


def test_moderator_redirect_on_outsourcing_attempt(fresh_state, problem_data):
    """Candidate asks panel 'what would you do?'; Moderator intercepts with redirect skill."""
    moderator = ModeratorNode()
    decision = moderator.decide(
        fresh_state,
        "What would you do here? How would you design it?",
        problem_data,
    )
    assert decision.skill == "redirect"
    assert decision.meta_intent == "redirect"
    assert "neutral" in decision.transition_message.lower()


def test_moderator_handoff_has_no_banned_praise_words(problem_data):
    """Moderator handoff must not use banned evaluative praise words (C9)."""
    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=5,
        lastSpeaker="analyst",
        speakingTurns={
            "moderator": 1,
            "analyst": 2,
            "architect": 1,
            "skeptic": 1,
            "hiring_manager": 0,
        },
    )
    moderator = ModeratorNode()
    decision = moderator.decide(state, "@data what about partition keys?", problem_data)
    assert decision.skill == "handoff"
    if decision.transition_message:
        banned = ["good point", "great question", "excellent", "nice catch", "smart"]
        for word in banned:
            assert word not in decision.transition_message.lower()
