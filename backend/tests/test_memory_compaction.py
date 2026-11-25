"""Unit & integration tests for memory compaction and refetchable tool-output clearing."""

from __future__ import annotations

import tempfile
from pathlib import Path

from designdojo.graph.analyst import analyst_node
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.graph.workers.memory_compactor import (
    memory_worker,
    refetch_tool_call,
)
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.main import app
from designdojo.mcp.server import (
    candidate_turn,
    compact_memory,
    refetch_tool_output,
    start_interview,
)
from designdojo.models.state import (
    ChatMessage,
    InterviewState,
    RequirementsState,
    ToolExecutionRecord,
)
from designdojo.observability.models import Trace
from designdojo.observability.store import LocalTraceStore
from designdojo.tools.hiring_tools import verify_quote
from fastapi.testclient import TestClient

client = TestClient(app)


def test_tool_output_clearing_preserves_recent_and_non_refetchable_records():
    """Old refetchable tools are cleared; recent tools and ledger tools stay intact."""
    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=8,
        toolCalls=[
            ToolExecutionRecord(
                tool="estimate_qps",
                caller="analyst",
                args={"volume": 100_000_000, "period": "month"},
                result={"avg_qps": 38.6},
                turn=2,
                refetchable=True,
            ),
            ToolExecutionRecord(
                tool="advance_stage",
                caller="moderator",
                args={"new_stage": "HIGH_LEVEL"},
                result=True,
                turn=3,
                refetchable=False,
            ),
            ToolExecutionRecord(
                tool="get_canon_pitfalls",
                caller="architect",
                args={"problem": "url-shortener"},
                result=["Naive central counter", "No caching layer"],
                turn=4,
                refetchable=True,
            ),
            ToolExecutionRecord(
                tool="simulate_load",
                caller="skeptic",
                args={"base_qps": 400.0, "multiplier": 100.0},
                result="Traffic surges to 40,000 QPS",
                turn=7,
                refetchable=True,
            ),
            ToolExecutionRecord(
                tool="stage_gate_status",
                caller="moderator",
                args={"stage": "DEEP_DIVE"},
                result={"ready_to_advance": False},
                turn=8,
                refetchable=True,
            ),
        ],
    )

    cleared = memory_worker.clear_stale_tool_outputs(state, keep_recent_tools=2, min_turn_age=2)
    assert cleared == 2
    assert state.memory.cleared_tool_outputs == 2

    # Old refetchable tools cleared with compact stub
    assert state.toolCalls[0].cleared is True
    assert "cleared: refetchable" in str(state.toolCalls[0].result)
    assert state.toolCalls[2].cleared is True
    assert "cleared: refetchable" in str(state.toolCalls[2].result)

    # Non-refetchable stage transition ledger untouched
    assert state.toolCalls[1].cleared is False
    assert state.toolCalls[1].result is True

    # Recent tools inside keep_recent_tools=2 untouched
    assert state.toolCalls[3].cleared is False
    assert state.toolCalls[4].cleared is False

    # Refetch recovers original deterministic data losslessly
    refetched_qps = refetch_tool_call(state.toolCalls[0], state)
    assert 38.0 <= refetched_qps["avg_qps"] <= 39.0
    refetched_pitfalls = refetch_tool_call(state.toolCalls[2], state)
    assert isinstance(refetched_pitfalls, list) and len(refetched_pitfalls) > 0


def test_rolling_compaction_summarizes_and_preserves_verbatim_messages():
    """Compaction summarizes old turns into state.memory while preserving HIR-002 quotes."""
    msgs = [
        ChatMessage(
            role="user" if i % 2 == 0 else "assistant",
            sender="candidate" if i % 2 == 0 else "analyst",
            content=(
                f"Turn {i}: We expect 100M URLs/month and use DynamoDB partition key."
                if i == 0
                else f"Dialogue message number {i} discussing architecture."
            ),
        )
        for i in range(12)
    ]
    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=7,
        requirements=RequirementsState(
            functional=["URL shortening"],
            scaleEstimates=["100M URLs/month"],
        ),
        componentsMentioned=["Load Balancer", "DynamoDB", "Redis"],
        messages=msgs,
    )

    compacted = memory_worker.compact_messages(
        state,
        keep_recent_messages=4,
        compact_threshold=10,
    )
    assert compacted is True
    assert state.memory.compaction_count == 1
    assert state.memory.compacted_up_to_index == 8
    assert "100M URLs/month" in state.memory.summary
    assert "DynamoDB" in state.memory.summary

    # Critical HIR-002 invariant: raw messages list is NEVER truncated
    assert len(state.messages) == 12
    assert verify_quote("100M URLs/month and use DynamoDB partition key", state.messages) is True

    # Prompt memory builder returns summary + only uncompacted recent slice
    summary, recent = memory_worker.build_prompt_memory(state, exclude_last=True)
    assert summary == state.memory.summary
    assert len(recent) == 3  # indices 8, 9, 10 (excluding index 11)

    # Analyst system prompt includes the compacted prior context block
    prob = ProblemLoader.load_problem("url-shortener")
    sys_prompt = analyst_node._build_system_prompt(prob, state)
    assert "### COMPACTED PRIOR CONTEXT" in sys_prompt
    assert "100M URLs/month" in sys_prompt


def test_sqlite_checkpoint_compaction_and_trace_pruning():
    """Checkpointer keeps turn 1 + last N turns; Trace store prunes older traces."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        ckpt_db = Path(tmpdir) / "interviews.db"
        cp = InterviewCheckpointer(db_path=str(ckpt_db))
        for turn in range(1, 11):
            st = InterviewState(problem="url-shortener", turnCount=turn)
            cp.save_state("sess-1", st)

        assert len(cp.list_checkpoints("sess-1")) == 10
        deleted = cp.compact_checkpoints(session_id="sess-1", keep_last_n=3, vacuum=True)
        assert deleted == 6  # keeps turn 1 + turns 8, 9, 10
        remaining_turns = [c["turn_count"] for c in cp.list_checkpoints("sess-1")]
        assert remaining_turns == [1, 8, 9, 10]
        latest = cp.get_latest_state("sess-1")
        assert latest is not None and latest.turnCount == 10

        trace_db = Path(tmpdir) / "traces.db"
        ts = LocalTraceStore(db_path=trace_db)
        for i in range(6):
            ts.save_trace(
                Trace(
                    trace_id=f"tr-{i}",
                    session_id="sess-1",
                    turn_number=i + 1,
                    created_at=f"2026-11-25T10:0{i}:00+00:00",
                    user_message=f"msg {i}",
                )
            )
        pruned = ts.prune_old_traces(keep_last_n=2, vacuum=True)
        assert pruned == 4
        remaining_traces = ts.list_traces(limit=10)
        assert len(remaining_traces) == 2


def test_mcp_and_rest_compact_memory_and_refetch_tool():
    """End-to-end MCP compact_memory / refetch_tool_output and REST /compact endpoint."""
    init = start_interview("url-shortener")
    sid = init["session_id"]

    for msg in [
        "What is the expected write volume?",
        "We expect 100M URLs/month and 10:1 read/write ratio.",
        "Do links expire or stay permanent?",
        "Are custom aliases in scope?",
        "Is click analytics in scope?",
    ]:
        candidate_turn(session_id=sid, user_message=msg)

    # Compact via MCP tool
    res = compact_memory(
        session_id=sid,
        keep_recent_messages=4,
        keep_recent_tools=1,
        prune_checkpoints=True,
    )
    assert res["compacted"] is True
    assert res["cleared_tool_outputs_now"] >= 1
    assert res["total_messages_preserved"] >= 10
    assert res["summary"]

    # Refetch cleared tool at index 0 (stage_gate_status)
    refetched = refetch_tool_output(session_id=sid, tool_index=0)
    assert refetched["was_cleared"] is True
    assert isinstance(refetched["refetched_result"], dict)
    assert "stage" in refetched["refetched_result"]

    # Compact endpoint via FastAPI REST route also succeeds
    api_res = client.post(f"/interview/{sid}/compact")
    assert api_res.status_code == 200
    assert api_res.json()["session_id"] == sid
