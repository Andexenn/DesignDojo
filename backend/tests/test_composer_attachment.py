"""Issue #35: a pasted image rides the turn request and is recorded as metadata."""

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

TINY_PNG = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _env(tmp_path: Path) -> TestClient:
    cfg = Settings(
        _env_file=None,
        deployment_mode="local",
        llm_provider="mock",
        jev_mode="off",
    )
    chk = InterviewCheckpointer(db_path=str(tmp_path / "attachment.db"))
    traces = LocalTraceStore(db_path=str(tmp_path / "traces.db"))
    service = InterviewService(checkpointer=chk, trace_store=traces)
    app = create_app(custom_settings=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_checkpointer] = lambda: chk
    app.dependency_overrides[get_interview_service] = lambda: service
    app.dependency_overrides[get_trace_store] = lambda: traces
    return TestClient(app)


def _start(client: TestClient) -> str:
    res = client.post("/interview/start", json={"problem": "url-shortener"})
    assert res.status_code == 200, res.text
    return res.json()["session_id"]


def _candidate_attachments(state: dict) -> list[dict]:
    for message in reversed(state.get("messages", [])):
        if message.get("sender") == "candidate":
            return list(message.get("attachments") or [])
    return []


def test_turn_with_image_records_attachment_metadata(tmp_path: Path) -> None:
    client = _env(tmp_path)
    session_id = _start(client)

    res = client.post(
        "/interview/turn",
        json={
            "session_id": session_id,
            "user_message": "This is the diagram I mean.",
            "attachments": [
                {
                    "name": "whiteboard.png",
                    "media_type": "image/png",
                    "data_url": TINY_PNG,
                }
            ],
        },
    )
    assert res.status_code == 200, res.text
    attachments = _candidate_attachments(res.json()["state"])
    assert attachments == [{"name": "whiteboard.png", "media_type": "image/png"}]

    # The bytes stay out of the checkpoint; only the reference is persisted.
    stored = client.get(f"/interview/{session_id}").json()["state"]
    assert _candidate_attachments(stored) == [
        {"name": "whiteboard.png", "media_type": "image/png"}
    ]


def test_unsupported_or_non_image_attachments_are_rejected(tmp_path: Path) -> None:
    client = _env(tmp_path)
    session_id = _start(client)

    gif = client.post(
        "/interview/turn",
        json={
            "session_id": session_id,
            "user_message": "GIF",
            "attachments": [
                {"name": "a.gif", "media_type": "image/gif", "data_url": TINY_PNG}
            ],
        },
    )
    assert gif.status_code == 422

    not_an_image = client.post(
        "/interview/turn",
        json={
            "session_id": session_id,
            "user_message": "Text",
            "attachments": [
                {
                    "name": "notes.txt",
                    "media_type": "image/png",
                    "data_url": "data:text/plain;base64,aGVsbG8=",
                }
            ],
        },
    )
    assert not_an_image.status_code == 422
