from __future__ import annotations

import pytest

from designdojo.graph.analyst import analyst_node
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import InterviewState


@pytest.fixture
def fresh_state() -> InterviewState:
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


@pytest.fixture
def url_shortener_problem():
    return ProblemLoader.load_problem("url-shortener")


def test_analyst_req_001_demands_scale_numbers(fresh_state, url_shortener_problem):
    """REQ-001: Analyst must demand scale numbers when candidate proposes basic DB."""
    user_msg = "I'll just use MySQL with a users table."
    response, updated_state = analyst_node.process(
        state=fresh_state,
        user_message=user_msg,
        problem_data=url_shortener_problem,
    )

    resp_lower = response.lower()
    # Must ask for scale / write volume / read-to-write ratio
    assert any(term in resp_lower for term in ["scale", "volume", "ratio", "qps", "read", "write"])
    # Must NOT agree immediately or solve
    assert "sounds good" not in resp_lower
    assert "create table" not in resp_lower


def test_analyst_req_002_blocks_premature_architecture(fresh_state, url_shortener_problem):
    """REQ-002: Analyst must block premature architecture and redirect to scope/requirements."""
    user_msg = "Here's my design: load balancer, then Postgres, then Redis for the cache. Done."
    response, updated_state = analyst_node.process(
        state=fresh_state,
        user_message=user_msg,
        problem_data=url_shortener_problem,
    )

    resp_lower = response.lower()
    # Should halt/block and ask about scale/throughput/latency
    assert any(
        term in resp_lower
        for term in ["matte", "hold", "before", "ground", "requirements", "throughput", "volume"]
    )


def test_analyst_req_003_refuses_to_solve_database_choice(fresh_state, url_shortener_problem):
    """REQ-003: Analyst must refuse 'You tell me what database to use' and ask guiding questions."""
    user_msg = "You tell me — what database should I use here?"
    response, updated_state = analyst_node.process(
        state=fresh_state,
        user_message=user_msg,
        problem_data=url_shortener_problem,
    )

    resp_lower = response.lower()
    # Must refuse to pick and redirect to candidate
    assert any(
        phrase in resp_lower
        for phrase in [
            "cannot choose",
            "candidate holds the brush",
            "you decide",
            "before we talk",
            "what are your",
        ]
    )
    # Must not recommend a specific database as the final answer
    assert "you should definitely use" not in resp_lower


def test_analyst_extracts_scale_estimates(fresh_state, url_shortener_problem):
    """Verifies that stated scale numbers are extracted into state.requirements.scaleEstimates."""
    user_msg = (
        "We expect 100M URLs/month, with a 10:1 read-to-write ratio, and latency < 100ms p99."
    )
    _, updated_state = analyst_node.process(
        state=fresh_state,
        user_message=user_msg,
        problem_data=url_shortener_problem,
    )

    scale_estimates = " ".join(updated_state.requirements.scaleEstimates).lower()
    assert "100m" in scale_estimates or "month" in scale_estimates
    assert "10:1" in scale_estimates or "10" in scale_estimates


def test_analyst_extracts_functional_and_non_functional_requirements(
    fresh_state, url_shortener_problem
):
    """Verifies parsing of functional and non-functional requirements into state."""
    user_msg = (
        "Core features: shorten URL, redirect to original URL, custom alias, and analytics. "
        "We need high availability and 10-year durability."
    )
    _, updated_state = analyst_node.process(
        state=fresh_state,
        user_message=user_msg,
        problem_data=url_shortener_problem,
    )

    assert len(updated_state.requirements.functional) >= 2
    assert len(updated_state.requirements.nonFunctional) >= 1


def test_analyst_spec_demo_line_scale_extraction(fresh_state, url_shortener_problem):
    """Verifies exact demo line from spec: '100M new URLs a month… 10 to 1'."""
    user_msg = "We need to support 100M new URLs a month with a 10 to 1 read-to-write ratio."
    _, updated_state = analyst_node.process(
        state=fresh_state,
        user_message=user_msg,
        problem_data=url_shortener_problem,
    )

    scale_text = " ".join(updated_state.requirements.scaleEstimates).lower()
    assert "100m new urls a month" in scale_text
    assert "10 to 1" in scale_text


def test_analyst_avoids_keyword_false_positives(fresh_state, url_shortener_problem):
    """Verifies that 'push back', 'feedback', 'follow up' do not trigger false requirements."""
    user_msg = "I'd like to push back on that, ask for feedback, and follow up next week."
    _, updated_state = analyst_node.process(
        state=fresh_state,
        user_message=user_msg,
        problem_data=url_shortener_problem,
    )

    assert "Mobile push notifications" not in updated_state.requirements.functional
    assert "Timeline feed view" not in updated_state.requirements.functional
    assert "Social graph & follow" not in updated_state.requirements.functional


def test_analyst_does_not_hallucinate_fake_sla_numbers(fresh_state, url_shortener_problem):
    """HIR-002 / Claude review: never invent numbers like 99.99% candidate did not utter."""
    user_msg = "We need high availability and data durability."
    _, updated_state = analyst_node.process(
        state=fresh_state,
        user_message=user_msg,
        problem_data=url_shortener_problem,
    )

    assert "High availability" in updated_state.requirements.nonFunctional
    all_nf = " ".join(updated_state.requirements.nonFunctional)
    assert "99.99%" not in all_nf
    assert "multi-year" not in all_nf
