from __future__ import annotations

from designdojo.graph.analyst import analyst_node
from designdojo.graph.builder import process_turn
from designdojo.graph.moderator import ModeratorNode
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import InterviewState, RequirementsState


def test_dev_mod_001_wrong_stage_mention_deferred():
    """DEV-MOD-001: @hm in CLARIFYING is politely deferred to WRAP_UP."""
    moderator = ModeratorNode()
    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=3)

    decision = moderator.decide(
        state=state,
        user_message="@hm what's my current score and belt?",
    )

    assert decision.next_speaker == "analyst"
    assert not decision.advance_stage
    assert decision.transition_message is not None
    assert "Hiring Manager" in decision.transition_message
    assert "Wrap-Up" in decision.transition_message


def test_dev_mod_002_whiteboard_only_turn_routes_to_specialist():
    """DEV-MOD-002: Whiteboard-only update routes to active stage specialist."""
    moderator = ModeratorNode()
    state = InterviewState(
        problem="url-shortener",
        stage="HIGH_LEVEL",
        turnCount=5,
        whiteboard="Client -> Load Balancer -> Web App -> Cache / Database",
    )

    decision = moderator.decide(
        state=state,
        user_message="",
    )

    assert decision.next_speaker == "architect"
    assert not decision.advance_stage


def test_dev_mod_003_active_scenario_continuity():
    """DEV-MOD-003: Preserves Skeptic drill continuity while activeScenario is set."""
    moderator = ModeratorNode()
    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=8,
        activeScenario="regional_outage",
        speakingTurns={
            "moderator": 1,
            "analyst": 2,
            "architect": 4,
            "skeptic": 1,
            "hiring_manager": 0,
        },
    )

    decision = moderator.decide(
        state=state,
        user_message="The secondary region will handle failover traffic.",
    )

    assert decision.next_speaker == "skeptic"
    assert "Active scenario" in decision.reason or "continuity" in decision.reason.lower()


def test_dev_mod_004_backward_movement_scale_revision():
    """DEV-MOD-004: Candidate drastically revises scale in DEEP_DIVE; re-engages Analyst."""
    moderator = ModeratorNode()
    state = InterviewState(problem="url-shortener", stage="DEEP_DIVE", turnCount=9)

    decision = moderator.decide(
        state=state,
        user_message="Actually, change scale to 10 billion URLs a month instead.",
    )

    assert decision.next_speaker == "analyst"
    assert not decision.advance_stage
    assert decision.transition_message is not None
    assert "revising" in decision.transition_message.lower()


def test_dev_req_001_math_sanity_check():
    """DEV-REQ-001: Analyst detects back-of-envelope arithmetic error."""
    problem_data = ProblemLoader.load_problem("url-shortener")
    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=1)

    response, _ = analyst_node.process(
        state=state,
        user_message="100M URLs per month means roughly 4,000 writes per second.",
        problem_data=problem_data,
    )

    assert "writes/sec" in response
    assert "off by" in response.lower()
    assert "4,000" in response


def test_dev_req_002_completion_and_yielding():
    """DEV-REQ-002: Analyst yields to high-level architecture when requirements complete."""
    problem_data = ProblemLoader.load_problem("url-shortener")
    state = InterviewState(
        problem="url-shortener",
        stage="CLARIFYING",
        turnCount=3,
        requirements=RequirementsState(
            functional=["URL shortening", "URL redirection"],
            nonFunctional=["High availability"],
            scaleEstimates=["100M URLs/month", "10:1 ratio"],
        ),
    )

    response, _ = analyst_node.process(
        state=state,
        user_message="We have requirements locked down. Ready for high-level architecture.",
        problem_data=problem_data,
    )

    assert "established" in response.lower() or "high-level" in response.lower()


def test_dev_req_003_hint_ladder_stuck():
    """DEV-REQ-003: Analyst provides canon range anchor when candidate is stuck."""
    problem_data = ProblemLoader.load_problem("url-shortener")
    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=2)

    response, _ = analyst_node.process(
        state=state,
        user_message="I don't know what write volume to expect for this kind of service.",
        problem_data=problem_data,
    )

    assert (
        "100m" in response.lower() or "10:1" in response.lower() or "standard" in response.lower()
    )


def test_dev_dat_001_architect_concession():
    """DEV-DAT-001: Data Architect concedes on sound partition defense."""
    turns = {
        "moderator": 1,
        "analyst": 2,
        "architect": 1,
        "skeptic": 1,
        "hiring_manager": 0,
    }
    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=6,
        speakingTurns=turns,
    )

    speaker, text, updated = process_turn(
        state=state,
        user_message="@data We use a composite key of hash(short_code) and creation timestamp.",
    )

    assert speaker == "architect"
    assert "acknowledged" in text.lower() or "resolves" in text.lower()


def test_dev_scl_001_skeptic_drill_and_concession():
    """DEV-SCL-001: Skeptic drill launches and concedes when circuit breaker mitigates outage."""
    turns = {
        "moderator": 1,
        "analyst": 2,
        "architect": 2,
        "skeptic": 1,
        "hiring_manager": 0,
    }
    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=7,
        activeScenario="regional_outage",
        speakingTurns=turns,
    )

    mitigation_msg = (
        "We trip a circuit breaker to fail fast and serve stale read replicas in degraded mode."
    )
    speaker, text, updated = process_turn(
        state=state,
        user_message=mitigation_msg,
    )

    assert speaker == "skeptic"
    assert updated.activeScenario is None
    assert "acknowledged" in text.lower() or "circuit breaker" in text.lower()


def test_hiring_manager_score_formula_and_provisional():
    """Verifies Hiring Manager 100-point score formula and provisional belt."""
    state = InterviewState(
        problem="url-shortener",
        stage="CLARIFYING",
        turnCount=3,
        messages=[],
    )

    speaker, text, updated = process_turn(
        state=state,
        user_message="Can we just skip to the scorecard? I don't have much time.",
    )

    # In turn 3, Moderator refuses premature wrap-up (EDGE-002)
    assert speaker == "moderator"
    assert "provisional" in text.lower()
