"""Model Context Protocol (MCP) STDIO server for DesignDojo.

Exposes DesignDojo's multi-agent interview panel as native MCP tools and resources
to any MCP host client (Claude Desktop, Cursor, Antigravity) over STDIO.
Automatically launches and terminates cleanly with the host client's process lifecycle.
"""

from __future__ import annotations

import json
from typing import Any

from mcp.server.mcpserver import MCPServer

from designdojo.graph.checkpointer import checkpointer
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.loaders.session_sampler import get_brief_belt_range
from designdojo.models.state import TurnRequest
from designdojo.services.interview_service import InterviewService

# Initialize the MCP Server instance
mcp_server = MCPServer(
    name="designdojo",
    instructions=(
        "DesignDojo 🥋 is a multi-agent system design interview panel with FAANG rubric rigor. "
        "Use list_problems to view available katas, start_interview to begin a sparring session, "
        "candidate_turn to talk to the panel, get_whiteboard to inspect the architecture diagram, "
        "and get_scorecard to evaluate evidence and earn a belt rating."
    ),
)

interview_service = InterviewService(checkpointer=checkpointer)


@mcp_server.tool()
def list_problems() -> list[dict[str, Any]]:
    """Lists all canonical system design interview problem katas available in DesignDojo."""
    problems = []
    for pid in ProblemLoader.list_problems():
        pdata = ProblemLoader.load_problem(pid)
        floor_b, ceil_b = get_brief_belt_range(pdata)
        problems.append(
            {
                "id": pid,
                "title": pdata.get("title", pid),
                "difficulty": pdata.get("difficulty", "beginner"),
                "belt": pdata.get("belt", floor_b),
                "belt_range": {"floor": floor_b, "ceiling": ceil_b},
                "prompt": pdata.get("prompt", ""),
            }
        )
    return problems


@mcp_server.tool()
def start_interview(
    problem_id: str | None = "url-shortener",
    target_belt: str | None = None,
) -> dict[str, Any]:
    """Starts a parameterized system design interview session.

    Args:
        problem_id: Problem ID (e.g. 'url-shortener', 'notification-service', 'news-feed').
            If omitted when target_belt is set, samples an eligible brief automatically.
        target_belt: Optional requested session belt ('white', 'yellow', 'green', 'blue', 'black').
    """
    res = interview_service.start_interview(problem_id, target_belt=target_belt)
    return {
        "session_id": res.session_id,
        "message": res.message,
        "problem": res.state.problem,
        "target_belt": res.state.target_belt,
        "belt_range": {
            "floor": res.state.session_belt_floor,
            "ceiling": res.state.session_belt_ceiling,
        },
        "difficulty_score": res.state.difficulty_score,
        "canonical_survives": res.state.canonical_survives,
        "stage": res.state.stage,
        "turn_count": res.state.turnCount,
        "active_speaker": res.state.lastSpeaker,
    }


@mcp_server.tool()
def candidate_turn(
    session_id: str,
    user_message: str,
    whiteboard: str | None = None,
) -> dict[str, Any]:
    """Executes one turn in the interview panel where candidate speaks or updates whiteboard.

    Args:
        session_id: The unique interview session ID returned by start_interview.
        user_message: What the candidate says to the interview panel.
        whiteboard: Optional updated whiteboard architecture text or diagram notes.
    """
    req = TurnRequest(session_id=session_id, user_message=user_message, whiteboard=whiteboard)
    res = interview_service.submit_turn(req)
    return {
        "session_id": res.session_id,
        "speaker": res.speaker,
        "response": res.response,
        "stage": res.state.stage,
        "turn_count": res.state.turnCount,
        "route": res.state.route,
        "banked_functional": res.state.requirements.functional,
        "banked_non_functional": res.state.requirements.nonFunctional,
        "banked_scale": res.state.requirements.scaleEstimates,
    }


@mcp_server.tool()
def get_whiteboard(session_id: str) -> dict[str, Any]:
    """Returns whiteboard text snapshot and parsed React Flow graph for a session."""
    state = checkpointer.get_latest_state(session_id)
    if not state:
        return {"error": f"Session '{session_id}' not found"}
    return {
        "session_id": session_id,
        "whiteboard": state.whiteboard,
        "nodes": [n.model_dump() for n in state.whiteboardGraph.nodes],
        "edges": [e.model_dump() for e in state.whiteboardGraph.edges],
        "components_mentioned": state.componentsMentioned,
    }


@mcp_server.tool()
def get_scorecard(session_id: str) -> dict[str, Any]:
    """Returns the candidate's current rubric evaluation, evidence quotes, and belt ranking."""
    state = checkpointer.get_latest_state(session_id)
    if not state:
        return {"error": f"Session '{session_id}' not found"}

    final_card = state.finalScorecard.model_dump() if state.finalScorecard else None
    draft_evidence = [e.model_dump() for e in state.scorecardDraft.evidence]

    return {
        "session_id": session_id,
        "stage": state.stage,
        "turn_count": state.turnCount,
        "evidence_count": len(draft_evidence),
        "evidence": draft_evidence,
        "final_scorecard": final_card,
    }


@mcp_server.resource("designdojo://problems/{problem_id}")
def get_problem_resource(problem_id: str) -> str:
    """Resource providing the full canon specification for a problem kata."""
    try:
        pdata = ProblemLoader.load_problem(problem_id)
        return json.dumps(pdata, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp_server.resource("designdojo://sessions/{session_id}/state")
def get_session_resource(session_id: str) -> str:
    """Resource providing the current InterviewState snapshot for an active session."""
    state = checkpointer.get_latest_state(session_id)
    if not state:
        return json.dumps({"error": f"Session '{session_id}' not found"})
    return state.model_dump_json(indent=2)


def run_stdio() -> None:
    """Runs the DesignDojo MCP server over STDIO transport."""
    mcp_server.run(transport="stdio")
