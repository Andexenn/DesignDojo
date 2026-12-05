"""Tests proving non-blocking asyncio event loop, shared session locking, and async HTTP clients."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import httpx
import pytest
from designdojo.core.dependencies import get_checkpointer
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.llm.client import UniversalLLMClient
from designdojo.llm.openjev_client import OpenJevClient
from designdojo.main import create_app
from designdojo.services import interview_service as interview_service_mod
from designdojo.services.interview_service import InterviewService


@pytest.mark.asyncio
async def test_event_loop_stays_responsive_during_slow_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A slow LLM/OpenJev turn running off-loop must never block concurrent /health requests."""
    chk = InterviewCheckpointer(db_path=str(tmp_path / "async_test.db"))
    test_app = create_app()
    test_app.state.interview_service = InterviewService(checkpointer=chk)
    test_app.dependency_overrides[get_checkpointer] = lambda: chk

    real_process_turn = interview_service_mod.process_turn

    def slow_process_turn(*args, **kwargs):
        time.sleep(0.45)
        return real_process_turn(*args, **kwargs)

    monkeypatch.setattr(interview_service_mod, "process_turn", slow_process_turn)

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        start_res = await client.post("/interview/start", json={"problem": "url-shortener"})
        assert start_res.status_code == 200
        session_id = start_res.json()["session_id"]

        turn_task = asyncio.create_task(
            client.post(
                "/interview/turn",
                json={
                    "session_id": session_id,
                    "user_message": "What is the expected write volume?",
                    "client_turn_id": "async-turn-1",
                },
            )
        )
        # Allow turn_task to enter slow_process_turn on the worker thread
        await asyncio.sleep(0.05)

        t0 = time.perf_counter()
        health_res = await client.get("/health")
        health_elapsed_ms = (time.perf_counter() - t0) * 1000

        assert health_res.status_code == 200
        assert health_res.json()["status"] == "healthy"
        # Before the async fix, /health waited >400ms for slow_process_turn to exit.
        assert health_elapsed_ms < 200.0, f"/health was blocked for {health_elapsed_ms:.1f}ms!"

        turn_res = await turn_task
        assert turn_res.status_code == 200


@pytest.mark.asyncio
async def test_shared_interview_service_rejects_second_same_session_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue #22: a second concurrent turn on one session gets 409, never overlaps."""
    chk = InterviewCheckpointer(db_path=str(tmp_path / "lock_test.db"))
    shared_service = InterviewService(checkpointer=chk)
    test_app = create_app()
    test_app.state.interview_service = shared_service
    test_app.dependency_overrides[get_checkpointer] = lambda: chk

    real_process_turn = interview_service_mod.process_turn
    active_inside = 0
    max_parallel_inside = 0

    def tracked_process_turn(*args, **kwargs):
        nonlocal active_inside, max_parallel_inside
        active_inside += 1
        max_parallel_inside = max(max_parallel_inside, active_inside)
        try:
            time.sleep(0.15)
            return real_process_turn(*args, **kwargs)
        finally:
            active_inside -= 1

    monkeypatch.setattr(interview_service_mod, "process_turn", tracked_process_turn)

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        start_res = await client.post("/interview/start", json={"problem": "url-shortener"})
        sid = start_res.json()["session_id"]

        r1, r2 = await asyncio.gather(
            client.post(
                "/interview/turn",
                json={"session_id": sid, "user_message": "First question?", "client_turn_id": "t1"},
            ),
            client.post(
                "/interview/turn",
                json={
                    "session_id": sid,
                    "user_message": "Second question?",
                    "client_turn_id": "t2",
                },
            ),
        )

    assert sorted([r1.status_code, r2.status_code]) == [200, 409]
    rejected = r1 if r1.status_code == 409 else r2
    assert rejected.headers["Retry-After"] == "1"
    assert max_parallel_inside == 1, "Same-session turns ran concurrently instead of rejecting!"
    assert shared_service._async_locks == {}, "Per-session asyncio.Lock was not evicted (leak)!"
    assert shared_service._turns_in_flight == set()


@pytest.mark.asyncio
async def test_async_llm_and_openjev_clients() -> None:
    """UniversalLLMClient.agenerate and OpenJevClient.ahealth/adecide run natively async."""

    def jev_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "device": "cpu", "rss_gib": 1.88})
        if request.url.path == "/decide":
            return httpx.Response(
                200,
                json={
                    "probability_method": "normalized_entailment_v1",
                    "probabilities": {"continue_interview": 0.99, "end_interview": 0.01},
                },
            )
        return httpx.Response(404)

    jev = OpenJevClient(
        base_url="http://openjev.test:8010",
        api_key="tok",
        async_transport=httpx.MockTransport(jev_handler),
    )
    health = await jev.ahealth()
    assert health["status"] == "ok"

    dec = await jev.adecide(
        state="Stage: CLARIFYING. Candidate: Done.",
        instructions="Exit?",
        options={"end_interview": "Yes", "continue_interview": "No"},
    )
    assert dec.top_option == ("continue_interview", pytest.approx(0.99))

    def llm_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "gpt-test",
                "choices": [{"message": {"content": "Async reply works."}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(llm_handler)) as mock_http:
        llm = UniversalLLMClient(
            provider="openai",
            api_key="sk-test",
            base_url="https://api.openai.test/v1",
            model="gpt-test",
        )
        res = await llm.agenerate(
            [{"role": "user", "content": "hi"}],
            http_client=mock_http,
        )
    assert res.content == "Async reply works."
    assert res.usage["total_tokens"] == 8
