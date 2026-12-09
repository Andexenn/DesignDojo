"""Tests for session-scoped belt parameterization, code difficulty scoring, and fair grading."""

from __future__ import annotations

from designdojo.constants.interview import (
    RUBRIC_DIMENSION_LABELS,
    RUBRIC_WEIGHTS,
    rubric_dimension_label,
)
from designdojo.graph.analyst import analyst_node
from designdojo.graph.workflow import InterviewGraphState, hiring_manager_speaker_node
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.loaders.session_sampler import (
    compute_difficulty_score,
    get_brief_belt_range,
    session_sampler,
    verify_preset_calibration,
)
from designdojo.main import app
from designdojo.models.state import EvidenceItem, InterviewState, RequirementsState
from designdojo.tools.hiring_tools import calculate_belt, calculate_score
from fastapi.testclient import TestClient

client = TestClient(app)


def test_brief_belt_ranges_and_unique_rubric_anchors():
    """Briefs carry structural [floor, ceiling] ranges and kata-specific rubric anchors."""
    url_prob = ProblemLoader.load_problem("url-shortener")
    notif_prob = ProblemLoader.load_problem("notification-service")
    feed_prob = ProblemLoader.load_problem("news-feed")

    assert get_brief_belt_range(url_prob) == ("white", "green")
    assert get_brief_belt_range(notif_prob) == ("white", "blue")
    assert get_brief_belt_range(feed_prob) == ("yellow", "black")

    # Ensure rubric anchors are domain-specific rather than copy-pasted placeholders
    assert url_prob["rubric_anchors"] != notif_prob["rubric_anchors"]
    assert notif_prob["rubric_anchors"] != feed_prob["rubric_anchors"]
    assert "Base62" in url_prob["rubric_anchors"]["data_modeling"]["3"]
    assert "DLQ" in notif_prob["rubric_anchors"]["scalability_reasoning"]["5"]
    assert "Snowflake" in feed_prob["rubric_anchors"]["data_modeling"]["3"]


def test_preset_difficulty_calibration_matches_all_labels():
    """Layer-3 code difficulty(session) reproduces every brief preset tier deterministically."""
    report = verify_preset_calibration()
    assert report["checked_presets"] >= 10
    assert report["calibrated"] is True, f"Mismatches: {report['mismatches']}"


def test_canonical_architecture_subversion_adds_difficulty_bump():
    """Breaking the canonical architecture adds +3 difficulty and separates memorization."""
    base_params = {
        "num_consistency_collisions": 1,
        "num_completeness_categories": 4,
        "num_assumed_basis_ticks_expected": 1,
        "architectural_thresholds_crossed": 2,
        "num_stakeholders": 2,
        "realtime_and_eventual_both_required": False,
        "canonical_architecture_survives": True,
    }
    broken_params = {**base_params, "canonical_architecture_survives": False}

    rep_survives = compute_difficulty_score(base_params)
    rep_broken = compute_difficulty_score(broken_params)
    assert rep_broken.score - rep_survives.score == 3.0


def test_sampler_filters_briefs_by_belt_range_and_overlaps_cleanly():
    """Belts filter briefs by [floor, ceiling] and compare hard-small vs easy-large sessions."""
    assert session_sampler.list_eligible_briefs("white") == [
        "notification-service",
        "rate-limiter",
        "url-shortener",
        "web-crawler",
    ]

    green_eligible = session_sampler.list_eligible_briefs("green")
    assert set(green_eligible) == {
        "chat-messaging",
        "news-feed",
        "notification-service",
        "payment-ledger",
        "rate-limiter",
        "ride-hailing",
        "url-shortener",
        "video-streaming",
        "vietnam-toll-network",
        "web-crawler",
    }

    black_eligible = session_sampler.list_eligible_briefs("black")
    assert set(black_eligible) == {
        "chat-messaging",
        "news-feed",
        "payment-ledger",
        "ride-hailing",
        "video-streaming",
        "vietnam-toll-network",
    }

    # Sampling green on URL shortener picks top-of-range parameters where canonical breaks
    url_green = session_sampler.sample_session(problem_id="url-shortener", target_belt="green")
    assert url_green.target_belt == "green"
    assert url_green.difficulty_report.canonical_survives is False

    # Sampling yellow on News Feed picks bottom-of-range hobby parameters where canonical survives
    feed_yellow = session_sampler.sample_session(problem_id="news-feed", target_belt="yellow")
    assert feed_yellow.target_belt == "yellow"
    assert feed_yellow.difficulty_report.canonical_survives is True

    # Sampling black auto-selects the narrowest black-ceiling brief
    black_session = session_sampler.sample_session(problem_id=None, target_belt="black")
    assert black_session.problem_id == "payment-ledger"
    assert black_session.target_belt == "black"
    assert black_session.difficulty_report.canonical_survives is False

    # Sampling with problem_id=None biases toward the problem whose ceiling sits closest to target
    green_auto = session_sampler.sample_session(problem_id=None, target_belt="green")
    assert green_auto.problem_id == "url-shortener"  # ceiling green (distance 0)
    assert green_auto.target_belt == "green"

    blue_auto = session_sampler.sample_session(problem_id=None, target_belt="blue")
    assert blue_auto.problem_id == "notification-service"  # ceiling blue (distance 0)
    assert blue_auto.target_belt == "blue"

    # Excluding recent problems advances cleanly to the next closest eligible brief
    green_next = session_sampler.sample_session(
        problem_id=None, target_belt="green", recent_problems=["url-shortener"]
    )
    assert green_next.problem_id == "web-crawler"


def test_sampler_clamps_explicit_problem_to_structural_ceiling():
    """Requesting black on url-shortener clamps to its structural green ceiling."""
    clamped = session_sampler.sample_session(problem_id="url-shortener", target_belt="black")
    assert clamped.ceiling_belt == "green"
    assert clamped.target_belt == "green"


def test_fair_belt_capping_prevents_farming_black_on_easy_session():
    """Acing a green-ceiling session earns Green (not Black); Black requires a Black ceiling."""
    perfect_scores = {
        "requirements_gathering": 5,
        "data_modeling": 5,
        "scalability_reasoning": 5,
        "trade_off_articulation": 5,
    }
    capped = calculate_score(perfect_scores, session_ceiling="green", insufficient_dims=0)
    assert capped["total_score"] == 100
    assert capped["raw_belt"] == "black"
    assert capped["belt"] == "green"
    assert capped["capped_by_ceiling"] is True

    uncapped = calculate_score(perfect_scores, session_ceiling="black", insufficient_dims=0)
    assert uncapped["belt"] == "black"
    assert uncapped["capped_by_ceiling"] is False


def test_insufficient_evidence_rule_bars_passing_belt():
    """Contract §2.5.3: >1 dimension lacking evidence caps passing belt at Yellow."""
    belt = calculate_belt(92, session_ceiling="black", insufficient_dims=2)
    assert belt == "yellow"


def test_hiring_manager_node_evaluates_evidence_instead_of_hardcoding():
    """Weak wrap-up evidence does not receive hardcoded 4/5 across dimensions."""
    prob = ProblemLoader.load_problem("news-feed")
    weak_state = InterviewState(
        problem="news-feed",
        stage="WRAP_UP",
        turnCount=10,
        session_belt_floor="yellow",
        session_belt_ceiling="black",
        requirements=RequirementsState(functional=["post item"]),
        scorecardDraft={
            "evidence": [
                EvidenceItem(rubric="requirements_gathering", quote="post item", turn=2)
            ]
        },
    )
    gstate = InterviewGraphState(
        state=weak_state,
        user_message="Give me my final scorecard.",
        problem_data=prob,
    )
    out = hiring_manager_speaker_node(gstate)
    card = out.state.finalScorecard
    assert card is not None
    assert card.total_score < 60
    assert card.belt == "white"


def test_scorecard_dimension_feedback_uses_human_readable_titles():
    """Scorecard feedback names dimensions in Title Case, never raw snake_case keys."""
    prob = ProblemLoader.load_problem("news-feed")
    state = InterviewState(
        problem="news-feed",
        stage="WRAP_UP",
        turnCount=10,
        session_belt_floor="yellow",
        session_belt_ceiling="black",
        requirements=RequirementsState(functional=["post item", "follow user"]),
        scorecardDraft={
            "evidence": [
                EvidenceItem(rubric="requirements_gathering", quote="post item", turn=2),
                EvidenceItem(rubric="data_modeling", quote="partition key", turn=4),
                EvidenceItem(rubric="scalability_reasoning", quote="replication", turn=6),
                EvidenceItem(
                    rubric="trade_off_articulation",
                    quote="we trade consistency for latency",
                    turn=8,
                ),
            ]
        },
    )
    gstate = InterviewGraphState(
        state=state,
        user_message="Give me my final scorecard.",
        problem_data=prob,
    )
    card = hiring_manager_speaker_node(gstate).state.finalScorecard
    assert card is not None
    assert set(card.dimensions) == set(RUBRIC_DIMENSION_LABELS)

    expected = {
        "requirements_gathering": "Requirements Gathering",
        "data_modeling": "Data Modeling",
        "scalability_reasoning": "Scalability Reasoning",
        "trade_off_articulation": "Trade-Off Articulation",
    }
    for dim, label in expected.items():
        feedback = card.dimensions[dim].feedback
        assert feedback == f"Assessed {label} against kata rubric anchors"
        assert "_" not in feedback

    # Fallback renders non-canonical keys cleanly too.
    assert rubric_dimension_label("future_dimension") == "Future Dimension"


def test_rubric_dimension_labels_cover_every_weighted_dimension():
    """Every weighted rubric dimension has a canonical human-readable label."""
    assert set(RUBRIC_DIMENSION_LABELS) == set(RUBRIC_WEIGHTS)


def test_api_start_with_target_belt_and_parameterized_analyst():
    """POST /interview/start initializes session params and Analyst uses them verbatim."""
    res = client.post(
        "/interview/start", json={"problem": "url-shortener", "target_belt": "white"}
    )
    assert res.status_code == 200
    data = res.json()
    state = InterviewState.model_validate(data["state"])
    assert state.target_belt == "white"
    assert state.session_belt_ceiling == "green"
    assert state.canonical_survives is True

    prob = ProblemLoader.load_problem("url-shortener")
    reply, _ = analyst_node.process(
        state=state,
        user_message="What is our expected write volume?",
        problem_data=prob,
    )
    assert "100K" in reply
