"""Unit tests for DesignDojo Model Context Protocol (MCP) server."""

from __future__ import annotations

import json
import pytest

from designdojo.mcp.server import (
    candidate_turn,
    get_problem_resource,
    get_scorecard,
    get_session_resource,
    get_whiteboard,
    list_problems,
    mcp_server,
    start_interview,
)


def test_mcp_server_initialization():
    """Verifies MCPServer is configured with name, instructions, and tools."""
    assert mcp_server.name == "designdojo"
    assert "DesignDojo" in mcp_server.instructions


def test_mcp_list_problems():
    """Verifies list_problems tool returns problem katas."""
    problems = list_problems()
    assert len(problems) >= 3
    ids = [p["id"] for p in problems]
    assert "url-shortener" in ids
    assert "notification-service" in ids
    assert "news-feed" in ids


def test_mcp_start_interview():
    """Verifies start_interview tool initializes a session."""
    res = start_interview("url-shortener")
    assert "session_id" in res
    assert res["problem"] == "url-shortener"
    assert res["stage"] == "CLARIFYING"
    assert res["turn_count"] == 1
    assert "Welcome" in res["message"] or "challenge" in res["message"].lower()


def test_mcp_candidate_turn_and_resources():
    """Verifies candidate_turn tool processes turns, and resources return valid JSON."""
    init = start_interview("url-shortener")
    session_id = init["session_id"]

    turn_res = candidate_turn(
        session_id=session_id,
        user_message="What is the expected write volume and read-to-write ratio?",
        whiteboard="Client -> Load Balancer -> Web App",
    )

    assert turn_res["session_id"] == session_id
    assert turn_res["speaker"] == "analyst"
    assert "100M" in turn_res["response"] or "10 to 1" in turn_res["response"]
    assert turn_res["stage"] == "CLARIFYING"

    # Inspect whiteboard
    wb = get_whiteboard(session_id)
    assert wb["session_id"] == session_id
    assert "Load Balancer" in wb["whiteboard"]

    # Inspect scorecard
    sc = get_scorecard(session_id)
    assert sc["session_id"] == session_id
    assert sc["stage"] == "CLARIFYING"

    # Read problem resource
    prob_res_str = get_problem_resource("url-shortener")
    prob_res = json.loads(prob_res_str)
    assert prob_res["id"] == "url-shortener"

    # Read session resource
    sess_res_str = get_session_resource(session_id)
    sess_res = json.loads(sess_res_str)
    assert sess_res["problem"] == "url-shortener"
