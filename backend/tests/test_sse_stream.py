from __future__ import annotations

import json

from designdojo.main import app
from designdojo.models.state import InterviewState, TurnResponse
from fastapi.testclient import TestClient

client = TestClient(app)


def _parse_sse(body: str) -> list[tuple[str | None, dict | None]]:
    """Parses raw SSE text into (event, data) frames, ignoring comments/retry."""
    frames: list[tuple[str | None, dict | None]] = []
    for raw in body.split("\n\n"):
        if not raw.strip():
            continue
        event: str | None = None
        data_lines: list[str] = []
        for line in raw.split("\n"):
            if line.startswith("event:"):
                event = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:") :].strip())
        if event is None and not data_lines:
            continue
        payload = json.loads("\n".join(data_lines)) if data_lines else None
        frames.append((event, payload))
    return frames


def _events(body: str) -> list[tuple[str, dict]]:
    return [(name, data) for name, data in _parse_sse(body) if name and data is not None]


def _start_session() -> str:
    res = client.post("/interview/start", json={"problem": "url-shortener"})
    assert res.status_code == 200
    return res.json()["session_id"]


def test_stream_headers_and_frame_order():
    session_id = _start_session()
    res = client.post(
        f"/interview/{session_id}/turns/stream",
        json={
            "session_id": session_id,
            "user_message": "We expect 100M URLs per month with a 10:1 read/write ratio.",
            "client_turn_id": "sse-test-1",
        },
    )

    assert res.status_code == 200
    assert res.headers["content-type"] == "text/event-stream; charset=utf-8"
    assert res.headers["cache-control"] == "no-cache, no-store, no-transform"
    assert res.headers["x-accel-buffering"] == "no"
    assert res.text.startswith("retry: 3000\n\n")

    events = _events(res.text)
    names = [name for name, _ in events]

    assert names[0] == "agent_status"
    assert events[0][1]["step"] == "analyzing"
    steps = [data.get("step") for name, data in events if name == "agent_status"]
    assert "routing" in steps
    assert "rendering" in steps
    assert steps[-1] == "speaking"
    assert events[[i for i, (n, _) in enumerate(events) if n == "agent_status"][-1]][1]["speaker"]

    first_token = names.index("token")
    assert names.index("agent_status") < first_token
    assert names[-1] == "done"
    assert names.count("done") == 1

    delta_text = "".join(data["delta"] for name, data in events if name == "token")
    done = events[-1][1]
    assert delta_text == done["response"]
    assert set(done) >= {
        "session_id",
        "speaker",
        "response",
        "state",
        "turn_count",
        "stage",
        "token_usage",
        "quota_remaining",
    }
    assert done["session_id"] == session_id
    assert done["turn_count"] == done["state"]["turnCount"]
    assert done["stage"] == done["state"]["stage"]
    assert done["token_usage"]["session_tokens_used"] == done["state"]["sessionTokensUsed"]
    assert done["quota_remaining"] is None


def test_stream_rejects_session_id_mismatch():
    res = client.post(
        "/interview/some-session/turns/stream",
        json={"session_id": "different-session", "user_message": "hello"},
    )
    assert res.status_code == 400


def test_stream_forwards_client_turn_id(monkeypatch):
    captured: dict[str, str | None] = {}
    service = app.state.interview_service
    original = service.asubmit_turn

    async def fake_submit(payload, *, credentials=None, progress=None):
        captured["client_turn_id"] = payload.client_turn_id
        return TurnResponse(
            session_id=payload.session_id,
            speaker="analyst",
            response="Captured reply.",
            state=InterviewState(problem="url-shortener"),
        )

    monkeypatch.setattr(service, "asubmit_turn", fake_submit)
    try:
        res = client.post(
            "/interview/session-1/turns/stream",
            json={
                "session_id": "session-1",
                "user_message": "hello",
                "client_turn_id": "turn-abc",
            },
        )
    finally:
        monkeypatch.setattr(service, "asubmit_turn", original)

    assert res.status_code == 200
    assert captured["client_turn_id"] == "turn-abc"
    events = _events(res.text)
    assert events[-1][0] == "done"
    assert events[-1][1]["response"] == "Captured reply."


def test_stream_emits_error_event_instead_of_500(monkeypatch):
    service = app.state.interview_service
    original = service.asubmit_turn

    async def boom(payload, *, credentials=None, progress=None):
        raise RuntimeError("pipeline exploded")

    monkeypatch.setattr(service, "asubmit_turn", boom)
    try:
        res = client.post(
            "/interview/session-1/turns/stream",
            json={"session_id": "session-1", "user_message": "hello"},
        )
    finally:
        monkeypatch.setattr(service, "asubmit_turn", original)

    assert res.status_code == 200
    events = _events(res.text)
    assert events[-1][0] == "error"
    assert "pipeline exploded" in events[-1][1]["message"]
    assert not any(name == "done" for name, _ in events)


def test_stream_frames_are_single_line_json():
    """Every emitted data line must stay on one line (WHATWG §9.2.6)."""
    session_id = _start_session()
    res = client.post(
        f"/interview/{session_id}/turns/stream",
        json={"session_id": session_id, "user_message": "Let's discuss caching."},
    )
    for line in res.text.split("\n"):
        if line.startswith("data:"):
            assert "\r" not in line
            json.loads(line[len("data:") :].strip())


def test_stream_emits_keepalive_while_turn_is_slow():
    """A turn slower than the keepalive interval must not look like a dead stream."""
    import asyncio

    from designdojo.models.state import TurnRequest
    from designdojo.services.turn_stream import stream_turn_events

    class SlowService:
        async def asubmit_turn(self, payload, *, credentials=None, progress=None):
            await asyncio.sleep(0.05)
            return TurnResponse(
                session_id="session-keepalive",
                speaker="analyst",
                response="Slow reply.",
                state=InterviewState(problem="url-shortener"),
            )

    class ConnectedRequest:
        async def is_disconnected(self) -> bool:
            return False

    async def collect() -> list[str]:
        frames: list[str] = []
        async for frame in stream_turn_events(
            service=SlowService(),  # type: ignore[arg-type]
            payload=TurnRequest(session_id="session-keepalive", user_message="hello"),
            credentials=None,
            request=ConnectedRequest(),  # type: ignore[arg-type]
            keepalive_seconds=0.01,
        ):
            frames.append(frame)
        return frames

    frames = asyncio.run(collect())
    assert ": keepalive\n\n" in frames
    assert frames[0] == "retry: 3000\n\n"
    events = _events("".join(frames))
    assert events[-1][0] == "done"
