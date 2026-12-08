"""Issue #22: one in-flight turn per session, rejected before any LLM work."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.models.state import TurnRequest, TurnResponse
from designdojo.services import interview_service as interview_service_mod
from designdojo.services.interview_service import InterviewService
from designdojo.services.turn_stream import stream_turn_events
from fastapi import HTTPException


def _service(tmp_path: Path) -> tuple[InterviewService, str]:
    chk = InterviewCheckpointer(db_path=str(tmp_path / "admission.db"))
    service = InterviewService(checkpointer=chk)
    started = service.start_interview("url-shortener")
    return service, started.session_id


def _payload(session_id: str, text: str, turn_id: str) -> TurnRequest:
    return TurnRequest(session_id=session_id, user_message=text, client_turn_id=turn_id)


@pytest.mark.asyncio
async def test_async_second_turn_is_rejected_before_the_llm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, sid = _service(tmp_path)
    real_process_turn = interview_service_mod.process_turn
    calls = 0

    def slow_process_turn(*args, **kwargs):
        nonlocal calls
        calls += 1
        time.sleep(0.25)
        return real_process_turn(*args, **kwargs)

    monkeypatch.setattr(interview_service_mod, "process_turn", slow_process_turn)

    first = _payload(sid, "First question?", "async-1")
    second = _payload(sid, "Second question?", "async-2")
    results = await asyncio.gather(
        service.asubmit_turn(first),
        service.asubmit_turn(second),
        return_exceptions=True,
    )

    successes = [result for result in results if isinstance(result, TurnResponse)]
    failures = [result for result in results if isinstance(result, HTTPException)]
    assert len(successes) == 1
    assert len(failures) == 1
    assert failures[0].status_code == 409
    assert failures[0].headers["Retry-After"] == "1"
    assert calls == 1, "the rejected turn must not reach process_turn / the LLM"
    assert successes[0].state.turnCount == 2
    assert service._turns_in_flight == set()


def test_threaded_second_turn_is_rejected_before_the_llm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, sid = _service(tmp_path)
    real_process_turn = interview_service_mod.process_turn
    started = threading.Event()
    release = threading.Event()
    calls = 0

    def blocking_process_turn(*args, **kwargs):
        nonlocal calls
        calls += 1
        started.set()
        assert release.wait(timeout=5)
        return real_process_turn(*args, **kwargs)

    monkeypatch.setattr(interview_service_mod, "process_turn", blocking_process_turn)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first_future = pool.submit(service.submit_turn, _payload(sid, "First?", "sync-1"))
        assert started.wait(timeout=2)
        second_future = pool.submit(service.submit_turn, _payload(sid, "Second?", "sync-2"))
        try:
            with pytest.raises(HTTPException) as rejected:
                second_future.result(timeout=2)
            assert rejected.value.status_code == 409
            assert rejected.value.headers["Retry-After"] == "1"
        finally:
            release.set()
        completed = first_future.result(timeout=5)

    assert completed.state.turnCount == 2
    assert calls == 1, "the rejected turn must not reach process_turn / the LLM"
    assert service._turns_in_flight == set()


def test_sequential_turns_are_unaffected(tmp_path: Path) -> None:
    service, sid = _service(tmp_path)

    first = service.submit_turn(_payload(sid, "First?", "seq-1"))
    second = service.submit_turn(_payload(sid, "Second?", "seq-2"))

    assert first.state.turnCount == 2
    assert second.state.turnCount == 3
    assert service._turns_in_flight == set()
    assert service._session_locks == {}
    assert service._async_locks == {}


def test_slot_is_released_after_a_failed_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, sid = _service(tmp_path)
    real_process_turn = interview_service_mod.process_turn

    def boom(*args, **kwargs):
        raise RuntimeError("pipeline exploded")

    monkeypatch.setattr(interview_service_mod, "process_turn", boom)
    with pytest.raises(RuntimeError):
        service.submit_turn(_payload(sid, "Will fail?", "fail-1"))
    assert service._turns_in_flight == set()

    monkeypatch.setattr(interview_service_mod, "process_turn", real_process_turn)
    recovered = service.submit_turn(_payload(sid, "Try again?", "fail-2"))
    assert recovered.state.turnCount == 2


@pytest.mark.asyncio
async def test_stream_surfaces_the_busy_rejection_as_a_retryable_error() -> None:
    class BusyService:
        async def asubmit_turn(self, payload, *, credentials=None, progress=None):
            raise HTTPException(
                status_code=409,
                detail="A turn is already running for this interview session.",
                headers={"Retry-After": "1"},
            )

    class ConnectedRequest:
        async def is_disconnected(self) -> bool:
            return False

    frames = [
        frame
        async for frame in stream_turn_events(
            service=BusyService(),  # type: ignore[arg-type]
            payload=TurnRequest(session_id="session-x", user_message="hello"),
            credentials=None,
            request=ConnectedRequest(),  # type: ignore[arg-type]
        )
    ]

    error_frame = next(frame for frame in frames if frame.startswith("event: error"))
    payload = json.loads(error_frame.split("data: ", 1)[1].strip())
    assert payload["status"] == 409
    assert payload["retryable"] is True
    assert payload["headers"]["Retry-After"] == "1"
    assert "already running" in payload["message"]


@pytest.mark.asyncio
async def test_a_cancelled_turn_releases_the_slot_without_leaking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A client disconnect cancels the awaiter; the worker still drains and releases."""
    service, sid = _service(tmp_path)
    real_process_turn = interview_service_mod.process_turn

    def slow_process_turn(*args, **kwargs):
        time.sleep(0.2)
        return real_process_turn(*args, **kwargs)

    monkeypatch.setattr(interview_service_mod, "process_turn", slow_process_turn)

    task = asyncio.create_task(
        service.asubmit_turn(_payload(sid, "Disconnected?", "cancel-1"))
    )
    await asyncio.sleep(0.02)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # The worker thread keeps the claim until its current turn settles.
    for _ in range(50):
        if not service._turns_in_flight:
            break
        await asyncio.sleep(0.02)
    assert service._turns_in_flight == set()
    assert service._async_locks == {}

    after = await service.asubmit_turn(_payload(sid, "After reconnect?", "cancel-2"))
    assert after.state.turnCount == 3

