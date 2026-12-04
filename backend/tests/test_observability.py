from __future__ import annotations

import tempfile
from pathlib import Path

from designdojo.graph.builder import process_turn
from designdojo.main import app
from designdojo.models.state import InterviewState
from designdojo.observability.models import Trace
from designdojo.observability.store import LocalTraceStore
from designdojo.observability.tracer import trace_turn
from fastapi.testclient import TestClient

client = TestClient(app)


def test_local_trace_store_lifecycle():
    """Verifies that traces can be persisted, retrieved, and summarized in SQLite."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "test_traces.db"
        store = LocalTraceStore(db_path=db_path)

        trace = Trace(
            session_id="test-session-1",
            turn_number=1,
            problem_id="url-shortener",
            stage="CLARIFYING",
            user_message="100M URLs per month",
            active_speaker="analyst",
            model="openai/gpt-4o-mini",
            provider="openrouter",
            prompt_tokens=250,
            completion_tokens=80,
            duration_ms=145.2,
        )

        store.save_trace(trace)

        # Retrieve single trace
        fetched = store.get_trace(trace.trace_id)
        assert fetched is not None
        assert fetched.session_id == "test-session-1"
        assert fetched.prompt_tokens == 250
        assert fetched.completion_tokens == 80
        assert fetched.total_tokens == 330

        # List traces
        traces_list = store.list_traces(session_id="test-session-1")
        assert len(traces_list) == 1
        assert traces_list[0]["active_speaker"] == "analyst"

        # Stats
        stats = store.get_stats()
        assert stats["total_traces"] == 1
        assert stats["error_count"] == 0
        assert stats["speakers"]["analyst"] == 1

        # Clear
        deleted = store.clear_traces(session_id="test-session-1")
        assert deleted == 1
        assert len(store.list_traces()) == 0


def test_trace_turn_context_manager():
    """Verifies span timing, nesting, and error capture."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "test_tracer.db"
        _ = LocalTraceStore(db_path=db_path)

        with trace_turn(
            session_id="sess-xyz",
            turn_number=2,
            stage="CLARIFYING",
            problem_id="url-shortener",
            user_message="Test message",
        ) as t:
            with t.span("step.one") as span1:
                span1.set_attribute("key1", "val1")

            with t.span("step.two") as span2:
                span2.set_attribute("key2", "val2")

        # Verify trace was finished and has 2 spans
        assert t.trace.status == "OK"
        assert len(t.trace.spans) == 2
        assert t.trace.duration_ms >= 0


def test_process_turn_generates_observability_trace():
    """Verifies that running process_turn automatically creates a trace."""
    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=1)
    speaker, text, updated = process_turn(
        state=state,
        user_message="We need 100M URLs per month with a 10:1 read/write ratio.",
        session_id="e2e-obs-session",
    )
    assert speaker == "analyst"

    # Verify via API
    res = client.get("/api/traces?session_id=e2e-obs-session")
    assert res.status_code == 200
    data = res.json()
    assert data["count"] >= 1
    first_trace = data["traces"][0]
    assert first_trace["session_id"] == "e2e-obs-session"
    assert first_trace["active_speaker"] == "analyst"

    # Verify full trace detail endpoint
    trace_id = first_trace["trace_id"]
    detail_res = client.get(f"/api/traces/{trace_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert len(detail["spans"]) >= 5
    span_names = [s["name"] for s in detail["spans"]]
    assert "turn" in span_names
    assert "turn_analyzer" in span_names
    assert "moderator.route" in span_names
    assert "analyst.render" in span_names
    assert "moderator.decide" not in span_names

    turn_span = next(s for s in detail["spans"] if s["name"] == "turn")
    timings = turn_span["attributes"].get("timings_ms") or {}
    assert "turn_analyzer_ms" in timings
    assert "moderator_ms" in timings
    assert "speaker_ms" in timings

    # Stage spans are nested under the turn and carry real durations, not 0.0.
    stage_spans = [s for s in detail["spans"] if s["parent_span_id"] == turn_span["span_id"]]
    assert {s["name"] for s in stage_spans} >= {
        "turn_analyzer",
        "moderator.route",
        "analyst.render",
    }
    assert any(s["duration_ms"] > 0 for s in stage_spans)
    stage_total = sum(s["duration_ms"] for s in stage_spans)
    assert abs(turn_span["duration_ms"] - stage_total) <= max(
        5.0, turn_span["duration_ms"] * 0.1
    )

    # Verify stats endpoint
    stats_res = client.get("/api/traces/stats")
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["total_traces"] >= 1


def test_trace_store_surrogate_resilience():
    """Verifies that traces with surrogate characters do not trigger UnicodeEncodeError."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "test_surrogates.db"
        store = LocalTraceStore(db_path=db_path)

        # Message with surrogate escape code point \udcc6
        surrogate_msg = "latency check \udcc6 p99 requirement"
        trace = Trace(
            session_id="test-surrogate-session",
            turn_number=1,
            problem_id="url-shortener",
            stage="CLARIFYING",
            user_message=surrogate_msg,
            active_speaker="analyst",
            model="openai/gpt-4o-mini",
            provider="openrouter",
            error_message="surrogate \udcc6 in error",
        )

        # Must not raise UnicodeEncodeError
        store.save_trace(trace)

        fetched = store.get_trace(trace.trace_id)
        assert fetched is not None
        assert "?" in fetched.user_message or "latency" in fetched.user_message


def test_process_turn_surrogate_resilience():
    """Verifies that process_turn safely accepts surrogate characters in user messages."""
    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=1)
    surrogate_input = "what is the maximum lantecy that you can approve \udcc6 ?"
    speaker, text, updated = process_turn(
        state=state,
        user_message=surrogate_input,
        session_id="surrogate-turn-session",
    )
    assert speaker in ("analyst", "moderator")
    assert len(text) > 0


def test_trace_store_computes_guard_rescue_stats():
    """Verifies get_stats() aggregates Guard Rescue Rate and violation counts once per trace."""
    from designdojo.observability.models import Span

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        store = LocalTraceStore(db_path=Path(tmpdir) / "guard_stats.db")

        clean_trace = Trace(
            session_id="guard-s1",
            turn_number=1,
            active_speaker="analyst",
            spans=[
                Span(
                    trace_id="t1",
                    name="moderator.decide",
                    attributes={
                        "output_guard_passed": True,
                        "output_guard_repaired": False,
                        "output_guard_retries": 0,
                        "output_guard_violations": [],
                        "output_guard_initial_violations": [],
                    },
                )
            ],
        )
        retried_trace = Trace(
            session_id="guard-s1",
            turn_number=2,
            active_speaker="skeptic",
            spans=[
                Span(
                    trace_id="t2",
                    name="moderator.decide",
                    attributes={
                        "output_guard_passed": True,
                        "output_guard_repaired": False,
                        "output_guard_retries": 1,
                        "output_guard_violations": [],
                        "output_guard_initial_violations": ["c2_multiple_questions:2"],
                    },
                ),
                Span(
                    trace_id="t2",
                    name="skeptic.process",
                    attributes={"output_guard_repaired": False},
                ),
            ],
        )
        repaired_trace = Trace(
            session_id="guard-s1",
            turn_number=3,
            active_speaker="architect",
            spans=[
                Span(
                    trace_id="t3",
                    name="moderator.decide",
                    attributes={
                        "output_guard_passed": False,
                        "output_guard_repaired": True,
                        "output_guard_retries": 1,
                        "output_guard_violations": ["empty_output"],
                        "output_guard_initial_violations": ["empty_output"],
                    },
                )
            ],
        )

        for tr in (clean_trace, retried_trace, repaired_trace):
            store.save_trace(tr)

        stats = store.get_stats()
        assert stats["guard_turns"] == 3
        assert stats["guard_rescued_turns"] == 2
        assert stats["guard_rescue_rate"] == 66.7
        assert stats["guard_violations"] == {
            "c2_multiple_questions:2": 1,
            "empty_output": 1,
        }
