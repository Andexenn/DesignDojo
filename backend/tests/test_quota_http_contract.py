"""Issue #21: the HTTP quota contract (headers, 429 body, dimensions)."""

from __future__ import annotations

import time
from pathlib import Path

import httpx
import pytest
from designdojo.config import Settings
from designdojo.core.auth import create_guest_token
from designdojo.core.dependencies import (
    get_checkpointer,
    get_interview_service,
    get_settings,
)
from designdojo.core.rate_limiter import free_tier_rate_limiter
from designdojo.core.usage_store import UsageStore
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.llm.client import LLMResponse, UniversalLLMClient
from designdojo.main import create_app
from designdojo.services.interview_service import InterviewService

TEST_SECRET = "quota-http-contract-secret"  # noqa: S105 - test-only signing secret


def _guest_headers() -> dict[str, str]:
    token = create_guest_token(
        guest_id="quota-http-guest", secret=TEST_SECRET, ttl_seconds=3600
    )
    return {"Authorization": f"Bearer {token}"}


def _cloud_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **overrides: object):
    values: dict[str, object] = {
        "deployment_mode": "cloud",
        "llm_provider": "mock",
        "auth_jwt_secret": TEST_SECRET,
        "jev_mode": "off",
        "free_tier_sessions_per_hour": 5,
        "free_tier_turns_per_hour": 5,
    }
    values.update(overrides)
    cfg = Settings(_env_file=None, **values)
    chk = InterviewCheckpointer(db_path=str(tmp_path / "quota-http.db"))
    service = InterviewService(checkpointer=chk)
    app = create_app(custom_settings=cfg)
    app.state.interview_service = service
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_checkpointer] = lambda: chk
    app.dependency_overrides[get_interview_service] = lambda: service

    # Keep this suite off the developer's real usage DB.
    monkeypatch.setattr(
        free_tier_rate_limiter,
        "store",
        UsageStore(db_path=str(tmp_path / "usage.db")),
    )
    free_tier_rate_limiter.reset()
    return app, cfg


def _fake_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_generate(self: UniversalLLMClient, messages, system_prompt=None, **kwargs):
        return LLMResponse(
            content="What throughput do you anticipate?",
            model=self.model,
            provider=self.provider,
            usage={"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
        )

    monkeypatch.setattr(UniversalLLMClient, "generate", fake_generate)


async def _start(client: httpx.AsyncClient) -> str:
    response = await client.post(
        "/interview/start",
        headers=_guest_headers(),
        json={"problem": "url-shortener"},
    )
    assert response.status_code == 200, response.text
    return response.json()["session_id"]


@pytest.mark.asyncio
async def test_successful_cloud_turn_returns_rate_limit_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path, monkeypatch, free_tier_turns_per_hour=5, free_tier_sessions_per_hour=5
    )
    _fake_llm(monkeypatch)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        sid = await _start(client)
        response = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "We expect 100M URLs per month.",
                "client_turn_id": "quota-header-1",
            },
        )

    assert response.status_code == 200, response.text
    assert response.headers["X-RateLimit-Limit"] == "5"
    assert response.headers["X-RateLimit-Remaining"] == "4"
    assert int(response.headers["X-RateLimit-Reset"]) > time.time()
    assert "Retry-After" not in response.headers


@pytest.mark.asyncio
async def test_turn_limit_429_has_headers_and_a_structured_body(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path, monkeypatch, free_tier_turns_per_hour=1, free_tier_sessions_per_hour=5
    )
    _fake_llm(monkeypatch)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        sid = await _start(client)
        first = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "First?",
                "client_turn_id": "quota-limit-1",
            },
        )
        assert first.status_code == 200, first.text

        rejected = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "Second?",
                "client_turn_id": "quota-limit-2",
            },
        )

    assert rejected.status_code == 429, rejected.text
    headers = rejected.headers
    body = rejected.json()
    assert headers["X-RateLimit-Limit"] == "1"
    assert headers["X-RateLimit-Remaining"] == "0"
    assert int(headers["X-RateLimit-Reset"]) > time.time()
    assert int(headers["Retry-After"]) > 0

    assert body["code"] == "QUOTA_EXCEEDED"
    assert body["dimension"] == "turns"
    assert body["limit"] == 1
    assert body["reset_at"] == int(headers["X-RateLimit-Reset"])
    assert body["retry_after"] == int(headers["Retry-After"])
    assert "byok" in body["upgrade_options"]
    assert body["detail"]


@pytest.mark.asyncio
async def test_session_limit_429_names_the_sessions_dimension(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path, monkeypatch, free_tier_sessions_per_hour=1, free_tier_turns_per_hour=5
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        first = await client.post(
            "/interview/start",
            headers=_guest_headers(),
            json={"problem": "url-shortener"},
        )
        assert first.status_code == 200, first.text
        rejected = await client.post(
            "/interview/start",
            headers=_guest_headers(),
            json={"problem": "url-shortener"},
        )

    assert rejected.status_code == 429, rejected.text
    body = rejected.json()
    assert rejected.headers["X-RateLimit-Limit"] == "1"
    assert rejected.headers["X-RateLimit-Remaining"] == "0"
    assert body["code"] == "QUOTA_EXCEEDED"
    assert body["dimension"] == "sessions"
    assert body["limit"] == 1
    assert body["reset_at"] == int(rejected.headers["X-RateLimit-Reset"])


@pytest.mark.asyncio
async def test_token_limit_429_names_the_tokens_dimension(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path,
        monkeypatch,
        free_tier_tokens_per_hour=1,
        free_tier_turns_per_hour=5,
        free_tier_sessions_per_hour=5,
    )
    _fake_llm(monkeypatch)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        sid = await _start(client)
        first = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "First?",
                "client_turn_id": "quota-token-1",
            },
        )
        assert first.status_code == 200, first.text
        rejected = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "Second?",
                "client_turn_id": "quota-token-2",
            },
        )

    assert rejected.status_code == 429, rejected.text
    body = rejected.json()
    assert rejected.headers["X-RateLimit-Limit"] == "1"
    assert rejected.headers["X-RateLimit-Remaining"] == "0"
    assert body["dimension"] == "tokens"
    assert body["limit"] == 1
    assert body["reset_at"] == int(rejected.headers["X-RateLimit-Reset"])


@pytest.mark.asyncio
async def test_successful_stream_turn_returns_rate_limit_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path, monkeypatch, free_tier_turns_per_hour=5, free_tier_sessions_per_hour=5
    )
    _fake_llm(monkeypatch)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        sid = await _start(client)
        response = await client.post(
            f"/interview/{sid}/turns/stream",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "Streamed question?",
                "client_turn_id": "quota-stream-1",
            },
        )

    assert response.status_code == 200, response.text
    assert response.headers["X-RateLimit-Limit"] == "5"
    assert response.headers["X-RateLimit-Remaining"] == "4"
    assert int(response.headers["X-RateLimit-Reset"]) > time.time()
    assert "Retry-After" not in response.headers


@pytest.mark.asyncio
async def test_successful_cloud_start_returns_session_rate_limit_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path, monkeypatch, free_tier_sessions_per_hour=5, free_tier_turns_per_hour=5
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/interview/start",
            headers=_guest_headers(),
            json={"problem": "url-shortener"},
        )

    assert response.status_code == 200, response.text
    assert response.headers["X-RateLimit-Limit"] == "5"
    assert response.headers["X-RateLimit-Remaining"] == "4"
    assert int(response.headers["X-RateLimit-Reset"]) > time.time()
    assert "Retry-After" not in response.headers

@pytest.mark.asyncio
async def test_dimensions_are_independent_in_combination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path,
        monkeypatch,
        free_tier_sessions_per_hour=1,
        free_tier_turns_per_hour=1,
        free_tier_tokens_per_hour=200_000,
    )
    _fake_llm(monkeypatch)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        sid = await _start(client)  # sessions: 1/1
        first_turn = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "First?",
                "client_turn_id": "combo-1",
            },
        )
        assert first_turn.status_code == 200, first_turn.text

        turn_rejection = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "Second?",
                "client_turn_id": "combo-2",
            },
        )
        session_rejection = await client.post(
            "/interview/start",
            headers=_guest_headers(),
            json={"problem": "url-shortener"},
        )

    assert turn_rejection.status_code == 429
    assert turn_rejection.json()["dimension"] == "turns"
    assert session_rejection.status_code == 429
    assert session_rejection.json()["dimension"] == "sessions"

@pytest.mark.asyncio
async def test_byok_bypasses_an_exhausted_free_tier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path, monkeypatch, free_tier_turns_per_hour=1, free_tier_sessions_per_hour=5
    )
    _fake_llm(monkeypatch)

    byok_headers = {
        "X-LLM-Provider": "openai",
        "X-LLM-API-Key": "sk-user-bypass-123456789012",
    }

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        sid = await _start(client)
        first = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "Free turn?",
                "client_turn_id": "byok-free-1",
            },
        )
        assert first.status_code == 200, first.text
        exhausted = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "Another free turn?",
                "client_turn_id": "byok-free-2",
            },
        )
        assert exhausted.status_code == 429

        byok = await client.post(
            "/interview/turn",
            headers={**_guest_headers(), **byok_headers},
            json={
                "session_id": sid,
                "user_message": "BYOK turn?",
                "client_turn_id": "byok-turn-1",
            },
        )

    assert byok.status_code == 200, byok.text
    assert "X-RateLimit-Limit" not in byok.headers
    assert "Retry-After" not in byok.headers

@pytest.mark.asyncio
async def test_usage_endpoint_reports_server_truth_after_a_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path, monkeypatch, free_tier_turns_per_hour=5, free_tier_sessions_per_hour=5
    )
    _fake_llm(monkeypatch)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        sid = await _start(client)
        before = await client.get("/interview/usage", headers=_guest_headers())
        assert before.status_code == 200, before.text

        turn = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "Usage question?",
                "client_turn_id": "usage-endpoint-1",
            },
        )
        assert turn.status_code == 200, turn.text
        after = await client.get("/interview/usage", headers=_guest_headers())
        assert after.status_code == 200, after.text

    before_body = before.json()
    after_body = after.json()
    assert before_body["free_tier"] is True
    assert before_body["exempt"] is False
    assert before_body["turns_limit"] == 5
    assert before_body["turns_used"] == 0
    assert before_body["turns_remaining"] == 5
    assert before_body["sessions_used"] == 1
    assert before_body["reset_at"] > time.time()

    assert after_body["turns_used"] == 1
    assert after_body["turns_remaining"] == 4
    assert after_body["reset_at"] == before_body["reset_at"]


@pytest.mark.asyncio
async def test_usage_endpoint_marks_byok_as_exempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path, monkeypatch, free_tier_turns_per_hour=1, free_tier_sessions_per_hour=5
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(
            "/interview/usage",
            headers={
                **_guest_headers(),
                "X-LLM-Provider": "openai",
                "X-LLM-API-Key": "sk-user-bypass-123456789012",
            },
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["free_tier"] is True
    assert body["exempt"] is True
    assert body["turns_remaining"] == 1


@pytest.mark.asyncio
async def test_turn_pacer_blocks_burst_without_consuming_hourly_quota(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path,
        monkeypatch,
        free_tier_turns_per_hour=10,
        free_tier_sessions_per_hour=5,
        free_tier_turn_pacer_burst=1,
        free_tier_turn_pacer_interval_seconds=30.0,
    )
    _fake_llm(monkeypatch)

    byok_headers = {
        "X-LLM-Provider": "openai",
        "X-LLM-API-Key": "sk-user-pacer-bypass-123456",
    }

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        sid = await _start(client)
        first = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "Turn 1",
                "client_turn_id": "pacer-1",
            },
        )
        assert first.status_code == 200, first.text
        assert first.headers["X-RateLimit-Limit"] == "10"
        assert first.headers["X-RateLimit-Remaining"] == "9"

        paced = await client.post(
            "/interview/turn",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "Turn 2 too fast",
                "client_turn_id": "pacer-2",
            },
        )
        assert paced.status_code == 429, paced.text
        body = paced.json()
        assert paced.headers["X-RateLimit-Limit"] == "1"
        assert paced.headers["X-RateLimit-Remaining"] == "0"
        assert int(paced.headers["Retry-After"]) > 0
        assert body["code"] == "RATE_LIMITED"
        assert body["dimension"] == "turns"
        assert "byok" in body["upgrade_options"]

        stream_paced = await client.post(
            f"/interview/{sid}/turns/stream",
            headers=_guest_headers(),
            json={
                "session_id": sid,
                "user_message": "Stream too fast",
                "client_turn_id": "pacer-stream-2",
            },
        )
        assert stream_paced.status_code == 429
        assert stream_paced.json()["code"] == "RATE_LIMITED"

        usage = await client.get("/interview/usage", headers=_guest_headers())
        assert usage.status_code == 200
        assert usage.json()["turns_used"] == 1
        assert usage.json()["turns_remaining"] == 9

        byok = await client.post(
            "/interview/turn",
            headers={**_guest_headers(), **byok_headers},
            json={
                "session_id": sid,
                "user_message": "BYOK turn bypasses pacer",
                "client_turn_id": "pacer-byok",
            },
        )
        assert byok.status_code == 200, byok.text
        assert "Retry-After" not in byok.headers


@pytest.mark.asyncio
async def test_global_llm_pacer_caps_aggregate_turns_across_users(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _cloud_app(
        tmp_path,
        monkeypatch,
        free_tier_turns_per_hour=10,
        free_tier_sessions_per_hour=5,
        free_tier_turn_pacer_burst=5,
        free_tier_turn_pacer_interval_seconds=15.0,
        global_llm_pacer_burst=1,
        global_llm_pacer_interval_seconds=30.0,
    )
    _fake_llm(monkeypatch)

    token_a = create_guest_token(guest_id="global-user-a", secret=TEST_SECRET, ttl_seconds=3600)
    token_b = create_guest_token(guest_id="global-user-b", secret=TEST_SECRET, ttl_seconds=3600)
    headers_a = {"Authorization": f"Bearer {token_a}", "X-Forwarded-For": "203.0.113.51"}
    headers_b = {"Authorization": f"Bearer {token_b}", "X-Forwarded-For": "203.0.113.52"}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        sid_a = (
            await client.post(
                "/interview/start", headers=headers_a, json={"problem": "url-shortener"}
            )
        ).json()["session_id"]
        sid_b = (
            await client.post(
                "/interview/start", headers=headers_b, json={"problem": "url-shortener"}
            )
        ).json()["session_id"]

        ok_a = await client.post(
            "/interview/turn",
            headers=headers_a,
            json={"session_id": sid_a, "user_message": "User A turn", "client_turn_id": "ga-1"},
        )
        assert ok_a.status_code == 200, ok_a.text

        rejected_b = await client.post(
            "/interview/turn",
            headers=headers_b,
            json={"session_id": sid_b, "user_message": "User B turn", "client_turn_id": "gb-1"},
        )
        assert rejected_b.status_code == 429, rejected_b.text
        body_b = rejected_b.json()
        assert body_b["code"] == "RATE_LIMITED"
        assert body_b["dimension"] == "global_llm"
        assert body_b["scope"] == "global"
        assert "byok" in body_b["upgrade_options"]
        assert int(rejected_b.headers["Retry-After"]) > 0

        usage_b = await client.get("/interview/usage", headers=headers_b)
        assert usage_b.status_code == 200
        assert usage_b.json()["turns_used"] == 0
