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
from designdojo.graph.workers.memory_compactor import refetch_tool_call
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.loaders.session_sampler import derive_brief_labels, get_brief_belt_range
from designdojo.models.state import TurnAction, TurnRequest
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
        default_belt, derived_difficulty = derive_brief_labels(floor_b, ceil_b)
        problems.append(
            {
                "id": pid,
                "title": pdata.get("title", pid),
                "difficulty": pdata.get("difficulty", derived_difficulty),
                "belt": pdata.get("belt", default_belt),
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
    user_message: str = "",
    whiteboard: str | None = None,
    action: TurnAction = "chat",
) -> dict[str, Any]:
    """Executes one turn in the interview panel where candidate speaks or updates whiteboard.

    Args:
        session_id: The unique interview session ID returned by start_interview.
        user_message: What the candidate says to the interview panel.
        whiteboard: Optional updated whiteboard architecture text or diagram notes.
        action: Optional explicit UI/protocol control action
            ('chat', 'request_wrap_up', 'confirm_provisional', 'advance_stage').
    """
    req = TurnRequest(
        session_id=session_id,
        user_message=user_message,
        whiteboard=whiteboard,
        action=action,
    )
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


@mcp_server.tool()
def compact_memory(
    session_id: str,
    keep_recent_messages: int = 6,
    keep_recent_tools: int = 4,
    prune_checkpoints: bool = False,
) -> dict[str, Any]:
    """Clears stale refetchable tool outputs and summarizes older turns into compact memory.

    Preserves verbatim candidate messages in state.messages for HIR-002 quote verification.
    """
    try:
        return interview_service.compact_session_memory(
            session_id=session_id,
            keep_recent_messages=keep_recent_messages,
            keep_recent_tools=keep_recent_tools,
            prune_checkpoints=prune_checkpoints,
        )
    except Exception as e:
        return {"error": str(e)}


@mcp_server.tool()
def refetch_tool_output(session_id: str, tool_index: int) -> dict[str, Any]:
    """Recomputes and returns a previously cleared refetchable tool call result."""
    state = checkpointer.get_latest_state(session_id)
    if not state:
        return {"error": f"Session '{session_id}' not found"}
    if tool_index < 0 or tool_index >= len(state.toolCalls):
        return {"error": f"tool_index {tool_index} out of range (0..{len(state.toolCalls) - 1})"}

    rec = state.toolCalls[tool_index]
    result = refetch_tool_call(rec, state)
    return {
        "session_id": session_id,
        "tool_index": tool_index,
        "tool": rec.tool,
        "args": rec.args,
        "was_cleared": rec.cleared,
        "refetched_result": result,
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
