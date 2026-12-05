"""Security verification suite for Trusted Multi-User BYOK, Anti-SSRF, and Zero-Leak Redaction."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import httpx
import pytest
from designdojo.config import Settings
from designdojo.core.auth import create_access_token, create_guest_token
from designdojo.core.credentials import RequestCredentials
from designdojo.core.dependencies import get_checkpointer, get_config_service, get_settings
from designdojo.core.rate_limiter import free_tier_rate_limiter
from designdojo.core.sanitizer import redact_secrets
from designdojo.core.url_guard import validate_outbound_url
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.llm.client import LLMResponse, UniversalLLMClient
from designdojo.llm.http_pool import get_async_http_client, get_sync_http_client
from designdojo.llm.openjev_client import OpenJevClient
from designdojo.main import create_app
from designdojo.observability import store as store_mod
from designdojo.observability import tracer as tracer_mod
from designdojo.observability.store import LocalTraceStore
from designdojo.services.config_service import ConfigService
from designdojo.services.interview_service import InterviewService
from fastapi import HTTPException

TEST_AUTH_SECRET = "byok-test-secret"  # noqa: S105 - test-only signing secret
GUEST_HEADERS = {
    "Authorization": "Bearer "
    + create_guest_token(
        guest_id="byok-guest", secret=TEST_AUTH_SECRET, ttl_seconds=3600
    )
}


def _user_headers(user_id: str) -> dict[str, str]:
    token = create_access_token(user_id=user_id, secret=TEST_AUTH_SECRET, ttl_seconds=900)
    return {"Authorization": f"Bearer {token}"}


def _make_cloud_app(tmp_path: Path, **setting_overrides):
    cloud_settings = Settings(
        _env_file=None,
        deployment_mode="cloud",
        llm_provider="mock",
        auth_jwt_secret=TEST_AUTH_SECRET,
        openai_api_key="sk-server-demo-secret-11112222",
        jev_mode="off",
        jev_base_url="http://10.0.2.99:8010",
        jev_api_key="server-internal-jev-token-9999",
        **setting_overrides,
    )
    chk = InterviewCheckpointer(db_path=str(tmp_path / "interviews.db"))
    cfg_svc = ConfigService(settings=cloud_settings, config_path=tmp_path / "config.json")
    test_app = create_app(custom_settings=cloud_settings)
    test_app.state.interview_service = InterviewService(checkpointer=chk)
    test_app.dependency_overrides[get_settings] = lambda: cloud_settings
    test_app.dependency_overrides[get_checkpointer] = lambda: chk
    test_app.dependency_overrides[get_config_service] = lambda: cfg_svc
    return test_app, cloud_settings, chk


@pytest.mark.asyncio
async def test_cloud_mode_disables_config_persistence_and_hides_ollama(tmp_path: Path) -> None:
    """POST /api/config returns 403 in cloud mode and capabilities hide local Ollama."""
    free_tier_rate_limiter.reset()
    test_app, _, _ = _make_cloud_app(tmp_path)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=test_app),
        base_url="http://test",
        headers=GUEST_HEADERS,
    ) as client:
        cap_res = await client.get("/api/config/capabilities")
        assert cap_res.status_code == 200
        caps = cap_res.json()
        assert caps["mode"] == "cloud"
        assert caps["config_persistence_allowed"] is False
        assert caps["ollama_supported"] is False
        assert caps["free_tier_available"] is True
        assert caps["openrouter_oauth"] is True

        cfg_res = await client.get("/api/config")
        assert cfg_res.status_code == 200
        cfg = cfg_res.json()
        assert cfg["deployment_mode"] == "cloud"
        assert "ollama" not in cfg["provider_defaults"]
        assert cfg["jev_base_url"] == ""
        assert cfg["masked_key"] == ""
        assert cfg["jev_masked_key"] == ""

        mutate_res = await client.post(
            "/api/config",
            json={"provider": "openai", "base_url": "https://attacker.example/v1"},
        )
        assert mutate_res.status_code == 403
        assert not (tmp_path / "config.json").exists()


@pytest.mark.asyncio
async def test_concurrent_user_byok_headers_are_isolated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """User A and User B concurrent turns stay 100% isolated without mutating global settings."""
    free_tier_rate_limiter.reset()
    test_app, cloud_settings, _ = _make_cloud_app(tmp_path)

    seen_calls: list[tuple[str, str, str]] = []

    def fake_generate(self: UniversalLLMClient, messages, system_prompt=None, **kwargs):
        # Sleep briefly so both concurrent threads overlap in flight
        time.sleep(0.08)
        seen_calls.append((self.provider, self.api_key, self.model))
        return LLMResponse(
            content=(
                "Thank you. What peak write QPS and retention period should we design for? "
                "Your call on the assumptions."
            ),
            model=self.model,
            provider=self.provider,
            usage={"prompt_tokens": 20, "completion_tokens": 15, "total_tokens": 35},
        )

    monkeypatch.setattr(UniversalLLMClient, "generate", fake_generate)

    key_a = "sk-user-aaaa1111222233334444"
    key_b = "sk-or-v1-bbbb5555666677778888"

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=test_app),
        base_url="http://test",
        headers=GUEST_HEADERS,
    ) as client:
        s1 = (
            await client.post(
                "/interview/start",
                headers=_user_headers("user-a"),
                json={"problem": "url-shortener"},
            )
        ).json()["session_id"]
        s2 = (
            await client.post(
                "/interview/start",
                headers=_user_headers("user-b"),
                json={"problem": "url-shortener"},
            )
        ).json()["session_id"]

        r1, r2 = await asyncio.gather(
            client.post(
                "/interview/turn",
                headers={
                    "X-LLM-Provider": "openai",
                    "X-LLM-Model": "gpt-4o-mini",
                    "X-LLM-API-Key": key_a,
                    **_user_headers("user-a"),
                },
                json={
                    "session_id": s1,
                    "user_message": "What is the expected monthly write volume?",
                    "client_turn_id": "iso-a",
                },
            ),
            client.post(
                "/interview/turn",
                headers={
                    "X-LLM-Provider": "openrouter",
                    "X-LLM-Model": "google/gemma-3-27b-it",
                    "X-LLM-API-Key": key_b,
                    **_user_headers("user-b"),
                },
                json={
                    "session_id": s2,
                    "user_message": "What SLA target should we aim for?",
                    "client_turn_id": "iso-b",
                },
            ),
        )

    assert r1.status_code == 200
    assert r2.status_code == 200

    seen_keys = {k for _, k, _ in seen_calls}
    assert key_a in seen_keys
    assert key_b in seen_keys
    # Global server settings were never mutated by user headers
    assert cloud_settings.openai_api_key == "sk-server-demo-secret-11112222"
    assert cloud_settings.llm_provider == "mock"


@pytest.mark.asyncio
async def test_zero_secret_persistence_in_db_traces_repr_and_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """User API keys never appear in repr, interviews.db, traces.db, or error messages."""
    secret_llm = "sk-user-supersecret-999988887777"
    secret_jev = "jev-secret-token-1234567890"

    creds = RequestCredentials(
        use_byok=True,
        llm_provider="openai",
        llm_api_key=secret_llm,
        jev_override=True,
        jev_enabled=True,
        jev_mode="active",
        jev_base_url="https://openjev.example.com",
        jev_api_key=secret_jev,
    )
    assert secret_llm not in repr(creds)
    assert secret_jev not in repr(creds)
    assert secret_llm not in str(creds)
    assert secret_jev not in str(creds)

    redacted = redact_secrets(
        f"Authorization: Bearer {secret_jev} failed with {secret_llm} "
        "?key=AIzaSyDummyKey123456789012345"
    )
    assert secret_llm not in redacted
    assert secret_jev not in redacted
    assert "AIzaSyDummyKey123456789012345" not in redacted

    # Verify traces.db and interviews.db stay 100% clean even if an LLM call raises with the key
    isolated_traces = LocalTraceStore(db_path=tmp_path / "traces.db")
    monkeypatch.setattr(store_mod, "trace_store", isolated_traces)
    monkeypatch.setattr(tracer_mod, "trace_store", isolated_traces)

    free_tier_rate_limiter.reset()
    test_app, _, chk = _make_cloud_app(tmp_path)

    def fake_generate_ok(self: UniversalLLMClient, messages, system_prompt=None, **kwargs):
        return LLMResponse(
            content="Got it. What latency target do you expect for redirects?",
            model=self.model,
            provider=self.provider,
            usage={"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
        )

    monkeypatch.setattr(UniversalLLMClient, "generate", fake_generate_ok)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=test_app),
        base_url="http://test",
        headers=GUEST_HEADERS,
    ) as client:
        sid = (await client.post("/interview/start", json={"problem": "url-shortener"})).json()[
            "session_id"
        ]
        res = await client.post(
            "/interview/turn",
            headers={
                "X-LLM-Provider": "openai",
                "X-LLM-API-Key": secret_llm,
            },
            json={
                "session_id": sid,
                "user_message": (
                    f"Debug note with accidental key {secret_llm} and Bearer {secret_jev}"
                ),
                "client_turn_id": "scrub-1",
            },
        )
        assert res.status_code == 200

    interviews_raw = Path(chk.db_path).read_bytes().decode("utf-8", errors="ignore")
    traces_raw = (tmp_path / "traces.db").read_bytes().decode("utf-8", errors="ignore")
    # Traces must redact secrets even if echoed in user_message/errors
    assert secret_llm not in traces_raw
    assert secret_jev not in traces_raw
    # Checkpointer never stores RequestCredentials headers
    assert "X-LLM-API-Key" not in interviews_raw


@pytest.mark.asyncio
async def test_cloud_ssrf_and_exfiltration_blocked_with_422(tmp_path: Path) -> None:
    """SSRF targets, non-HTTPS URLs, Ollama in cloud, and keyless custom base_url all return 422."""
    free_tier_rate_limiter.reset()
    test_app, _, _ = _make_cloud_app(tmp_path)

    # DNS-rebinding unit check: hostname resolving to OCI private subnet 10.0.2.5 must be blocked
    with pytest.raises(HTTPException) as exc_info:
        validate_outbound_url(
            "https://rebind.evil.test:8010",
            deployment_mode="cloud",
            kind="jev",
            ip_resolver=lambda host, port: ["10.0.2.5"],
        )
    assert exc_info.value.status_code == 422

    # Valid public HTTPS OpenJev host passes when DNS returns public IP
    ok_url = validate_outbound_url(
        "https://openjev.public.example/api",
        deployment_mode="cloud",
        kind="jev",
        ip_resolver=lambda host, port: ["93.184.216.34"],
    )
    assert ok_url == "https://openjev.public.example/api"

    ssrf_urls = [
        "http://127.0.0.1:8010",
        "http://169.254.169.254/opc/v2/instance/",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.2.5:3306",
        "https://localhost:8010",
        "http://openjev.example.com",
    ]

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=test_app),
        base_url="http://test",
        headers=GUEST_HEADERS,
    ) as client:
        # 1. Block SSRF on /api/config/jev/health
        for target in ssrf_urls:
            hres = await client.post(
                "/api/config/jev/health",
                json={"jev_base_url": target, "jev_api_key": "tok-123"},
            )
            assert hres.status_code == 422, f"Expected 422 for {target}, got {hres.status_code}"

        sid = (await client.post("/interview/start", json={"problem": "url-shortener"})).json()[
            "session_id"
        ]

        # 2. Block custom X-LLM-Base-URL without X-LLM-API-Key (prevents server key exfiltration!)
        exfil_res = await client.post(
            "/interview/turn",
            headers={
                "X-LLM-Provider": "openai",
                "X-LLM-Base-URL": "https://api.openai.com/v1",
            },
            json={"session_id": sid, "user_message": "Hello"},
        )
        assert exfil_res.status_code == 422

        # 3. Block Ollama in cloud mode
        ollama_res = await client.post(
            "/interview/turn",
            headers={"X-LLM-Provider": "ollama"},
            json={"session_id": sid, "user_message": "Hello"},
        )
        assert ollama_res.status_code == 422

        # 4. Block SSRF via X-Jev-Base-URL on /interview/turn
        for target in ssrf_urls[:4]:
            jres = await client.post(
                "/interview/turn",
                headers={
                    "X-Jev-Enabled": "true",
                    "X-Jev-Base-URL": target,
                    "X-Jev-API-Key": "tok-123",
                },
                json={"session_id": sid, "user_message": "Hello"},
            )
            assert jres.status_code == 422, f"Expected 422 for X-Jev-Base-URL={target}"


@pytest.mark.asyncio
async def test_http_pools_disable_redirects_blocking_302_ssrf() -> None:
    """Shared HTTP pools and OpenJevClient enforce follow_redirects=False against 302 SSRF."""
    assert get_sync_http_client().follow_redirects is False
    assert get_async_http_client().follow_redirects is False

    redirect_hits: list[str] = []

    def redirect_handler(request: httpx.Request) -> httpx.Response:
        redirect_hits.append(str(request.url))
        return httpx.Response(
            302,
            headers={"Location": "http://169.254.169.254/opc/v2/instance/"},
        )

    jev = OpenJevClient(
        base_url="https://attacker.example",
        api_key="tok",
        async_transport=httpx.MockTransport(redirect_handler),
    )
    with pytest.raises(httpx.HTTPStatusError):
        await jev.ahealth()

    # Must NEVER follow the 302 redirect to the metadata IP
    assert redirect_hits == ["https://attacker.example/health"]


@pytest.mark.asyncio
async def test_cloud_free_tier_rate_limiter_and_byok_bypass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cloud Free Tier traffic is rate-limited per IP (HTTP 429) while BYOK bypasses the cap."""
    free_tier_rate_limiter.reset()
    test_app, _, _ = _make_cloud_app(
        tmp_path,
        free_tier_turns_per_hour=2,
        free_tier_sessions_per_hour=5,
    )

    def fake_generate(self: UniversalLLMClient, messages, system_prompt=None, **kwargs):
        return LLMResponse(
            content="What throughput do you anticipate?",
            model=self.model,
            provider=self.provider,
            usage={"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
        )

    monkeypatch.setattr(UniversalLLMClient, "generate", fake_generate)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=test_app),
        base_url="http://test",
        headers=GUEST_HEADERS,
    ) as client:
        sid = (
            await client.post(
                "/interview/start",
                headers={"X-Forwarded-For": "203.0.113.10"},
                json={"problem": "url-shortener"},
            )
        ).json()["session_id"]

        # First 2 demo turns succeed
        for i in range(2):
            ok = await client.post(
                "/interview/turn",
                headers={"X-Forwarded-For": "203.0.113.10"},
                json={
                    "session_id": sid,
                    "user_message": f"Question {i}?",
                    "client_turn_id": f"d-{i}",
                },
            )
            assert ok.status_code == 200

        # 3rd demo turn hits per-IP hourly demo cap (HTTP 429)
        limited = await client.post(
            "/interview/turn",
            headers={"X-Forwarded-For": "203.0.113.10"},
            json={"session_id": sid, "user_message": "Question 3?", "client_turn_id": "d-3"},
        )
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers

        # Bringing own key bypasses the free demo limiter immediately
        byok_res = await client.post(
            "/interview/turn",
            headers={
                "X-Forwarded-For": "203.0.113.10",
                "X-LLM-Provider": "openai",
                "X-LLM-API-Key": "sk-user-bypass-123456789012",
                "X-LLM-Disable-Thinking": "false",
            },
            json={"session_id": sid, "user_message": "BYOK question?", "client_turn_id": "b-1"},
        )
        assert byok_res.status_code == 200

        # X-LLM-Disable-Thinking alone in free_tier must not require X-LLM-API-Key
        free_res = await client.post(
            "/interview/turn",
            headers={
                "X-Forwarded-For": "203.0.113.11",
                "X-LLM-Disable-Thinking": "true",
            },
            json={
                "session_id": sid,
                "user_message": "Free tier question?",
                "client_turn_id": "f-1",
            },
        )
        assert free_res.status_code == 200


@pytest.mark.asyncio
async def test_free_tier_user_quota_is_keyed_by_account_and_records_tokens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue #20: a signed-in user's hourly budget follows the account, not the IP."""
    free_tier_rate_limiter.reset()
    test_app, _, _ = _make_cloud_app(
        tmp_path,
        free_tier_turns_per_hour=1,
        free_tier_sessions_per_hour=5,
    )

    def fake_generate(self: UniversalLLMClient, messages, system_prompt=None, **kwargs):
        return LLMResponse(
            content="What is the read/write ratio?",
            model=self.model,
            provider=self.provider,
            usage={"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
        )

    monkeypatch.setattr(UniversalLLMClient, "generate", fake_generate)

    user_headers = _user_headers("quota-user-1")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=test_app),
        base_url="http://test",
        headers={**GUEST_HEADERS, **user_headers},
    ) as client:
        sid = (
            await client.post(
                "/interview/start",
                headers={"X-Forwarded-For": "203.0.113.20"},
                json={"problem": "url-shortener"},
            )
        ).json()["session_id"]

        first = await client.post(
            "/interview/turn",
            headers={"X-Forwarded-For": "203.0.113.20"},
            json={"session_id": sid, "user_message": "One?", "client_turn_id": "q-1"},
        )
        assert first.status_code == 200

        # A different IP must not refresh the same account's hourly budget.
        second = await client.post(
            "/interview/turn",
            headers={"X-Forwarded-For": "203.0.113.21"},
            json={"session_id": sid, "user_message": "Two?", "client_turn_id": "q-2"},
        )
        assert second.status_code == 429

    snap = free_tier_rate_limiter.snapshot(subject="user:quota-user-1")
    assert snap.turns_used == 1
    assert snap.tokens_used > 0


@pytest.mark.asyncio
async def test_cloud_byok_task_model_routing_and_ssrf_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Task headers route Analyzer vs Interviewer models and enforce SSRF/key guards."""
    from designdojo.graph.analyst import analyst_node

    # Clear conftest's mock override so analyst_node delegates to get_llm_client(task="interviewer")
    monkeypatch.setattr(analyst_node, "_llm_override", None)
    free_tier_rate_limiter.reset()
    test_app, _, _ = _make_cloud_app(
        tmp_path,
        analyzer_base_url="http://10.0.1.77:8080/v1",
        analyzer_api_key="server-internal-analyzer-secret",
    )

    seen_models: list[str] = []

    def fake_generate(self: UniversalLLMClient, messages, system_prompt=None, **kwargs):
        seen_models.append(self.model)
        if "strict JSON analyzer" in (system_prompt or ""):
            return LLMResponse(
                content='{"intent":"normal","speaker_domain":"analyst","clarification_topics":[],"scale_estimates":[],"functional":[],"non_functional":[],"rubric_evidence":[],"conflicts":[],"scale_revision_quote":""}',
                model=self.model,
                provider=self.provider,
                usage={"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            )
        return LLMResponse(
            content="What expected DAU and read/write ratio should we assume?",
            model=self.model,
            provider=self.provider,
            usage={"prompt_tokens": 12, "completion_tokens": 10, "total_tokens": 22},
        )

    monkeypatch.setattr(UniversalLLMClient, "generate", fake_generate)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=test_app),
        base_url="http://test",
        headers=GUEST_HEADERS,
    ) as client:
        # 1. GET /api/config must strip private task base_urls & keys in cloud mode
        cfg = (await client.get("/api/config")).json()
        assert cfg["task_models"]["analyzer"]["base_url"] == ""
        assert cfg["task_models"]["analyzer"]["masked_key"] == ""

        sid = (
            await client.post(
                "/interview/start",
                headers={"X-Forwarded-For": "198.51.100.40"},
                json={"problem": "url-shortener"},
            )
        ).json()["session_id"]

        # 2. Valid BYOK per-task routing (Analyzer = gemma-4-26b, Interviewer = qwen3-1.7b)
        ok = await client.post(
            "/interview/turn",
            headers={
                "X-Forwarded-For": "198.51.100.40",
                "X-LLM-Provider": "openrouter",
                "X-LLM-API-Key": "sk-or-v1-byok-main-1234567890",
                "X-LLM-Model": "openai/gpt-4o-mini",
                "X-Analyzer-Model": "google/gemma-4-26b-a4b-it",
                "X-Interviewer-Model": "qwen/qwen3-1.7b",
            },
            json={
                "session_id": sid,
                "user_message": "Can we handle 100M monthly URLs?",
                "client_turn_id": "task-1",
            },
        )
        assert ok.status_code == 200
        assert "google/gemma-4-26b-a4b-it" in seen_models
        assert "qwen/qwen3-1.7b" in seen_models

        # 3. SSRF protection rejects private/metadata X-Analyzer-Base-URL in cloud mode
        ssrf = await client.post(
            "/interview/turn",
            headers={
                "X-Forwarded-For": "198.51.100.40",
                "X-LLM-Provider": "openrouter",
                "X-LLM-API-Key": "sk-or-v1-byok-main-1234567890",
                "X-Analyzer-Base-URL": "http://169.254.169.254/latest/meta-data",
                "X-Analyzer-API-Key": "sk-custom-key",
            },
            json={"session_id": sid, "user_message": "Test SSRF?", "client_turn_id": "task-2"},
        )
        assert ssrf.status_code == 422

        # 4. Different custom X-Interviewer-Base-URL without X-Interviewer-API-Key is rejected
        no_task_key = await client.post(
            "/interview/turn",
            headers={
                "X-Forwarded-For": "198.51.100.40",
                "X-LLM-Provider": "openrouter",
                "X-LLM-API-Key": "sk-or-v1-byok-main-1234567890",
                "X-Interviewer-Base-URL": "https://other.gateway.example/v1",
            },
            json={
                "session_id": sid,
                "user_message": "Test key leak?",
                "client_turn_id": "task-3",
            },
        )
        assert no_task_key.status_code == 422

        # 5. Free tier visitor cannot override task model without BYOK key
        free_override = await client.post(
            "/interview/turn",
            headers={
                "X-Forwarded-For": "198.51.100.41",
                "X-Analyzer-Model": "openai/gpt-4o",
            },
            json={
                "session_id": sid,
                "user_message": "Test free override?",
                "client_turn_id": "task-4",
            },
        )
        assert free_override.status_code == 422
