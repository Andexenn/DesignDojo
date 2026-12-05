"""Issue #37: rewinding to a checkpoint branches the interview without merging branches."""

from __future__ import annotations

from pathlib import Path

from designdojo.config import Settings
from designdojo.core.dependencies import (
    get_checkpointer,
    get_interview_service,
    get_settings,
    get_trace_store,
)
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.main import create_app
from designdojo.observability.store import LocalTraceStore
from designdojo.services.interview_service import InterviewService
from fastapi.testclient import TestClient


def _env(tmp_path: Path) -> tuple[TestClient, InterviewCheckpointer]:
    cfg = Settings(
        _env_file=None,
        deployment_mode="local",
        llm_provider="mock",
        jev_mode="off",
    )
    chk = InterviewCheckpointer(db_path=str(tmp_path / "rewind.db"))
    traces = LocalTraceStore(db_path=str(tmp_path / "traces.db"))
    service = InterviewService(checkpointer=chk, trace_store=traces)
    app = create_app(custom_settings=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_checkpointer] = lambda: chk
    app.dependency_overrides[get_interview_service] = lambda: service
    app.dependency_overrides[get_trace_store] = lambda: traces
    return TestClient(app), chk


def _start(client: TestClient) -> str:
    res = client.post("/interview/start", json={"problem": "url-shortener"})
    assert res.status_code == 200, res.text
    return res.json()["session_id"]


def _turn(
    client: TestClient,
    session_id: str,
    message: str,
    turn_id: str,
) -> dict:
    res = client.post(
        "/interview/turn",
        json={
            "session_id": session_id,
            "user_message": message,
            "client_turn_id": turn_id,
        },
    )
    assert res.status_code == 200, res.text
    return res.json()


def _rewind(client: TestClient, session_id: str, turn_count: int) -> dict:
    res = client.post(
        f"/interview/{session_id}/rewind",
        json={"turn_count": turn_count},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _candidate_messages(state: dict) -> list[str]:
    return [
        str(message.get("content") or "")
        for message in state.get("messages", [])
        if message.get("sender") == "candidate"
    ]


def test_rewind_restores_state_and_reanswers_the_same_turn(tmp_path: Path) -> None:
    client, _ = _env(tmp_path)
    session_id = _start(client)

    _turn(client, session_id, "First answer about caching.", "t2")
    _turn(client, session_id, "Second answer about sharding.", "t3")

    restored = _rewind(client, session_id, 2)

    assert restored["state"]["turnCount"] == 1
    assert _candidate_messages(restored["state"]) == []
    assert [cp["turn_count"] for cp in restored["checkpoints"]] == [1]

    branched = _turn(client, session_id, "Different answer about queues.", "t2b")
    assert branched["state"]["turnCount"] == 2
    assert _candidate_messages(branched["state"]) == [
        "Different answer about queues."
    ]


def test_rewind_is_idempotent_when_retried(tmp_path: Path) -> None:
    client, _ = _env(tmp_path)
    session_id = _start(client)
    _turn(client, session_id, "Answer to replace.", "t2")

    first = _rewind(client, session_id, 2)
    second = _rewind(client, session_id, 2)

    assert first["state"]["turnCount"] == second["state"]["turnCount"] == 1
    assert [cp["turn_count"] for cp in second["checkpoints"]] == [1]
    assert _candidate_messages(second["state"]) == []


def test_rewind_discards_the_abandoned_branch(tmp_path: Path) -> None:
    client, chk = _env(tmp_path)
    session_id = _start(client)

    _turn(client, session_id, "Branch A turn two.", "t2")
    _turn(client, session_id, "Branch A turn three.", "t3")

    _rewind(client, session_id, 2)
    _turn(client, session_id, "Branch B turn two.", "t2b")
    final = _turn(client, session_id, "Branch B turn three.", "t3b")

    assert _candidate_messages(final["state"]) == [
        "Branch B turn two.",
        "Branch B turn three.",
    ]
    # The old turn-3 checkpoint was replaced, never merged back in.
    checkpoint_three = chk.get_state_at_turn(session_id, 3)
    assert checkpoint_three is not None
    assert _candidate_messages(checkpoint_three.model_dump()) == [
        "Branch B turn two.",
        "Branch B turn three.",
    ]


def test_rewind_invalidates_cached_turns_from_the_abandoned_branch(tmp_path: Path) -> None:
    client, _ = _env(tmp_path)
    session_id = _start(client)

    _turn(client, session_id, "Abandoned answer.", "reused-id")
    _rewind(client, session_id, 2)

    # Reusing the abandoned client_turn_id must not replay its cached response.
    reanswered = _turn(client, session_id, "Replacement answer.", "reused-id")

    assert _candidate_messages(reanswered["state"]) == ["Replacement answer."]
    assert reanswered["state"]["turnCount"] == 2


def test_rewind_rejects_the_opening_turn_and_future_turns(tmp_path: Path) -> None:
    client, _ = _env(tmp_path)
    session_id = _start(client)
    _turn(client, session_id, "Only answer.", "t2")

    opening = client.post(
        f"/interview/{session_id}/rewind",
        json={"turn_count": 1},
    )
    # Schema-level rejection: turn 1 is the opening prompt, not a candidate answer.
    assert opening.status_code == 422

    future = client.post(
        f"/interview/{session_id}/rewind",
        json={"turn_count": 9},
    )
    assert future.status_code == 409

    missing = client.post(
        "/interview/does-not-exist/rewind",
        json={"turn_count": 2},
    )
    assert missing.status_code == 404

    no_session = client.post(
        "/interview/00000000-0000-0000-0000-000000000000/rewind",
        json={"turn_count": 2},
    )
    assert no_session.status_code == 404
