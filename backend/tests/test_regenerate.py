"""Issue #34: regenerating the last turn replaces it without double-applying state."""

from __future__ import annotations

import json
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

QUESTION = "We expect 100M URLs per month with a 10:1 read/write ratio."


def _env(tmp_path: Path) -> tuple[TestClient, InterviewCheckpointer]:
    cfg = Settings(
        _env_file=None,
        deployment_mode="local",
        llm_provider="mock",
        jev_mode="off",
    )
    chk = InterviewCheckpointer(db_path=str(tmp_path / "regenerate.db"))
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


def _turn(client: TestClient, session_id: str, message: str, turn_id: str) -> dict:
    res = client.post(
        "/interview/turn",
        json={"session_id": session_id, "user_message": message, "client_turn_id": turn_id},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _regenerate(client: TestClient, session_id: str, turn: int, turn_id: str) -> dict:
    res = client.post(
        "/interview/turn",
        json={
            "session_id": session_id,
            "user_message": "",
            "client_turn_id": turn_id,
            "regenerate_turn": turn,
        },
    )
    assert res.status_code == 200, res.text
    return res.json()


def _candidate_messages(state: dict) -> list[str]:
    return [
        str(message.get("original_content") or message.get("content") or "")
        for message in state.get("messages", [])
        if message.get("sender") == "candidate"
    ]


def _done_event(body: str) -> dict:
    for raw in body.split("\n\n"):
        event = None
        data_lines: list[str] = []
        for line in raw.split("\n"):
            if line.startswith("event:"):
                event = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:") :].strip())
        if event == "done" and data_lines:
            return json.loads("\n".join(data_lines))
    raise AssertionError("No done event in stream")


def test_regenerate_replaces_the_last_turn_instead_of_appending(tmp_path: Path) -> None:
    client, chk = _env(tmp_path)
    sid = _start(client)
    first = _turn(client, sid, QUESTION, "t-1")["state"]
    assert first["turnCount"] == 2
    original_messages = len(first["messages"])
    assert len(_candidate_messages(first)) == 1

    regenerated = _regenerate(client, sid, 2, "regen-1")["state"]

    assert regenerated["turnCount"] == 2
    assert len(regenerated["messages"]) == original_messages
    assert len(_candidate_messages(regenerated)) == 1
    assert chk.get_state_at_turn(sid, 3) is None
    assert chk.get_latest_state(sid).turnCount == 2  # type: ignore[union-attr]


def test_regenerate_retry_is_idempotent(tmp_path: Path) -> None:
    client, chk = _env(tmp_path)
    sid = _start(client)
    _turn(client, sid, QUESTION, "t-1")

    first = _regenerate(client, sid, 2, "regen-idempotent")
    second = _regenerate(client, sid, 2, "regen-idempotent")

    assert second["response"] == first["response"]
    assert second["state"]["turnCount"] == 2
    assert len(second["state"]["messages"]) == len(first["state"]["messages"])
    assert chk.get_state_at_turn(sid, 3) is None


def test_regenerate_works_over_the_sse_turn_stream(tmp_path: Path) -> None:
    client, chk = _env(tmp_path)
    sid = _start(client)
    first = _turn(client, sid, QUESTION, "t-1")["state"]
    original_messages = len(first["messages"])

    res = client.post(
        f"/interview/{sid}/turns/stream",
        json={
            "session_id": sid,
            "user_message": "",
            "client_turn_id": "regen-sse",
            "regenerate_turn": 2,
        },
    )

    assert res.status_code == 200, res.text
    done = _done_event(res.text)
    assert done["state"]["turnCount"] == 2
    assert len(done["state"]["messages"]) == original_messages
    assert chk.get_state_at_turn(sid, 3) is None


def test_regenerate_rejects_a_stage_action_turn(tmp_path: Path) -> None:
    client, _ = _env(tmp_path)
    sid = _start(client)
    res = client.post(
        "/interview/turn",
        json={
            "session_id": sid,
            "user_message": "",
            "action": "advance_stage",
            "client_turn_id": "stage-1",
        },
    )
    assert res.status_code == 200, res.text

    regen = client.post(
        "/interview/turn",
        json={
            "session_id": sid,
            "user_message": "",
            "client_turn_id": "regen-stage",
            "regenerate_turn": 2,
        },
    )

    assert regen.status_code == 409
    assert "candidate message" in regen.json()["detail"].lower()


def test_regenerate_rewrites_the_original_cached_response(tmp_path: Path) -> None:
    client, _ = _env(tmp_path)
    sid = _start(client)
    _turn(client, sid, QUESTION, "t-original")

    regenerated = _regenerate(client, sid, 2, "regen-rewrite")
    retried_original = client.post(
        "/interview/turn",
        json={
            "session_id": sid,
            "user_message": QUESTION,
            "client_turn_id": "t-original",
        },
    )

    assert retried_original.status_code == 200, retried_original.text
    assert retried_original.json()["response"] == regenerated["response"]
    assert retried_original.json()["state"]["turnCount"] == 2


def test_regenerate_rejects_an_older_turn(tmp_path: Path) -> None:
    client, _ = _env(tmp_path)
    sid = _start(client)
    _turn(client, sid, QUESTION, "t-1")
    _turn(client, sid, "Can you sketch the read path?", "t-2")

    res = client.post(
        "/interview/turn",
        json={
            "session_id": sid,
            "user_message": "",
            "client_turn_id": "regen-old",
            "regenerate_turn": 2,
        },
    )

    assert res.status_code == 409
    assert "most recent" in res.json()["detail"].lower()


def test_regenerate_rejects_when_the_pre_turn_checkpoint_is_gone(tmp_path: Path) -> None:
    client, chk = _env(tmp_path)
    sid = _start(client)
    _turn(client, sid, QUESTION, "t-1")
    _turn(client, sid, "Can you sketch the read path?", "t-2")

    # Keep turn 1 and the latest turn only, which removes the base checkpoint for turn 3.
    chk.compact_checkpoints(session_id=sid, keep_last_n=1)
    assert chk.get_state_at_turn(sid, 2) is None

    res = client.post(
        "/interview/turn",
        json={
            "session_id": sid,
            "user_message": "",
            "client_turn_id": "regen-missing-base",
            "regenerate_turn": 3,
        },
    )

    assert res.status_code == 409
    assert "checkpoint" in res.json()["detail"].lower()
