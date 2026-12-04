from __future__ import annotations

from pathlib import Path

from designdojo import config as config_mod
from designdojo.config import Settings
from designdojo.core.auth import create_guest_token
from designdojo.core.dependencies import (
    get_config_service,
    get_interview_service,
    get_settings,
)
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.main import app
from designdojo.models.state import ChatMessage, InterviewState, ScorecardResult
from designdojo.services.config_service import ConfigService
from designdojo.services.interview_service import InterviewService
from fastapi.testclient import TestClient

client = TestClient(app)


def test_static_web_serving():
    """Verifies root serves compiled static UI when present, or clean API status JSON otherwise."""
    static_index = (
        Path(__file__).resolve().parents[1] / "src" / "designdojo" / "static" / "index.html"
    )
    response = client.get("/")
    assert response.status_code == 200
    if static_index.is_file():
        assert "text/html" in response.headers.get("content-type", "")
        assert "DesignDojo" in response.text
        assert 'property="og:title"' in response.text
        assert 'property="og:description"' in response.text
        assert 'content="http://testserver/og-image.png"' in response.text
        assert 'name="twitter:card"' in response.text
        og_img_res = client.get("/og-image.png")
        assert og_img_res.status_code == 200
        assert "image/png" in og_img_res.headers.get("content-type", "")
    else:
        assert "application/json" in response.headers.get("content-type", "")
        assert "DesignDojo" in response.json().get("service", "")


def test_get_and_update_config(tmp_path: Path, monkeypatch):
    """Verifies GET/POST /api/config BYOK configuration without touching home dir."""
    monkeypatch.setattr(config_mod, "USER_CONFIG_PATH", tmp_path / "missing_user_config.json")
    isolated_settings = Settings(_env_file=None, llm_provider="mock")
    isolated_service = ConfigService(
        settings=isolated_settings,
        config_path=tmp_path / "config.json",
    )
    app.dependency_overrides[get_config_service] = lambda: isolated_service
    try:
        # Test GET
        get_res = client.get("/api/config")
        assert get_res.status_code == 200
        data = get_res.json()
        assert "provider" in data
        assert "model" in data
        assert "has_key" in data
        assert "provider_defaults" in data
        assert "openrouter" in data["provider_defaults"]

        # Test POST update
        post_res = client.post(
            "/api/config",
            json={
                "provider": "openrouter",
                "model": "openai/gpt-4o-mini",
                "base_url": "https://openrouter.ai/api/v1",
            },
        )
        assert post_res.status_code == 200
        post_data = post_res.json()
        assert post_data["status"] == "updated"
        assert post_data["provider"] == "openrouter"
        assert post_data["model"] == "openai/gpt-4o-mini"
        assert post_data["jev_enabled"] is False
        assert post_data["jev_mode"] == "off"
        assert (tmp_path / "config.json").exists()

        # Enabling OpenJev without credentials must fail with 422
        missing_key_res = client.post(
            "/api/config",
            json={
                "jev_enabled": True,
                "jev_base_url": "http://127.0.0.1:8010",
            },
        )
        assert missing_key_res.status_code == 422

        # Enabling OpenJev with invalid URL must fail with 422
        bad_url_res = client.post(
            "/api/config",
            json={
                "jev_enabled": True,
                "jev_base_url": "not-a-url",
                "jev_api_key": "jev-secret-token",
            },
        )
        assert bad_url_res.status_code == 422

        # Enabling OpenJev with valid URL + API key activates Jev cleanly
        enable_jev_res = client.post(
            "/api/config",
            json={
                "jev_enabled": True,
                "jev_mode": "active",
                "jev_strategy": "selective",
                "jev_base_url": "http://127.0.0.1:8010",
                "jev_api_key": "jev-secret-token-1234",
            },
        )
        assert enable_jev_res.status_code == 200
        jev_on = enable_jev_res.json()
        assert jev_on["jev_enabled"] is True
        assert jev_on["jev_mode"] == "active"
        assert jev_on["jev_has_key"] is True

        # Toggling OpenJev back to False falls back cleanly to LLM (mode="off")
        disable_jev_res = client.post("/api/config", json={"jev_enabled": False})
        assert disable_jev_res.status_code == 200
        jev_off = disable_jev_res.json()
        assert jev_off["jev_enabled"] is False
        assert jev_off["jev_mode"] == "off"

        # Toggle Non-Thinking optimization and verify persistence
        thinking_res = client.post("/api/config", json={"llm_disable_thinking": False})
        assert thinking_res.status_code == 200
        assert thinking_res.json()["llm_disable_thinking"] is False
        get_after = client.get("/api/config")
        assert get_after.status_code == 200
        assert get_after.json()["llm_disable_thinking"] is False
    finally:
        app.dependency_overrides.pop(get_config_service, None)


def test_problems_metadata():
    """Verifies that /interview/problems returns rich details for frontend cards."""
    res = client.get("/interview/problems")
    assert res.status_code == 200
    data = res.json()
    assert "problems" in data
    assert "details" in data
    assert len(data["details"]) >= 3
    first = data["details"][0]
    assert "id" in first
    assert "title" in first
    assert "belt" in first


def test_benchmarks_endpoint_and_advisory():
    """Verifies GET /api/benchmarks exposes the 9-model empirical catalog and decision engines."""
    from designdojo.constants.benchmarks import evaluate_model_advisory

    res = client.get("/api/benchmarks")
    assert res.status_code == 200
    payload = res.json()
    assert len(payload["models"]) == 18
    assert len([r for r in payload["models"] if r["jev_mode"] == "off"]) == 9
    assert len([r for r in payload["models"] if r["jev_mode"] == "active"]) == 9
    distinct_models = {row["model"] for row in payload["models"]}
    assert distinct_models == {
        "gemma-4-26b",
        "qwen3.5:4B",
        "gemma-4-e4b",
        "granite-4.2-3b",
        "lfm2.5-8b-a1b",
        "phi-4-mini-instruct",
        "qwen3-1.7b",
        "gemma-3-1b-qat",
        "llama-3.2-1b",
    }
    assert len(payload["decision_engines"]) == 4
    assert {e["model"] for e in payload["decision_engines"]} == {
        "AlexWortega/openjev",
        "openjev/qwen3.5-0.8b-nli-v2s-long",
        "decider-flash-v1.3",
        "kev-4b",
    }
    assert any(p["model"] == "qwen3.5:4B" for p in payload["presets"])
    assert evaluate_model_advisory("qwen3.5:4B", disable_thinking=True)["level"] == "info"
    assert evaluate_model_advisory("qwen3.5:4B", disable_thinking=False)["level"] == "warning"
    assert evaluate_model_advisory("lfm2.5-8b-a1b", disable_thinking=True)["level"] == "warning"
    assert evaluate_model_advisory("phi-4-mini-instruct")["level"] == "warning"


def test_list_provider_models_discovery_and_cloud_ssrf(tmp_path: Path, monkeypatch):
    """Tests POST /api/config/models parsing (llama/Ollama) and cloud SSRF guard."""
    from designdojo.services import config_service as cs_mod

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self) -> dict:
            return self._payload

    class _FakeAsyncClient:
        async def get(self, url: str, headers=None, params=None, timeout=None):
            _ = (headers, params, timeout)
            if url == "http://192.168.20.166:8080/v1/models":
                return _FakeResp(
                    200,
                    {
                        "data": [
                            {
                                "id": "qwen3.5:4B",
                                "owned_by": "llamacpp",
                                "status": {"value": "loaded"},
                                "context_length": 262144,
                            },
                            {
                                "id": "gemma-4-e4b",
                                "owned_by": "llamacpp",
                                "status": {"value": "unloaded"},
                                "context_length": 131072,
                            },
                        ]
                    },
                )
            if url == "http://localhost:11434/api/tags":
                return _FakeResp(
                    200,
                    {"models": [{"name": "qwen2.5-coder:7b"}, {"name": "llama3.1:8b"}]},
                )
            return _FakeResp(404, {})

    monkeypatch.setattr(cs_mod, "get_async_http_client", lambda: _FakeAsyncClient())

    local_settings = Settings(_env_file=None, llm_provider="openai", deployment_mode="local")
    local_service = ConfigService(settings=local_settings, config_path=tmp_path / "c1.json")
    app.dependency_overrides[get_config_service] = lambda: local_service
    try:
        res = client.post(
            "/api/config/models",
            json={"provider": "openai", "base_url": "http://192.168.20.166:8080/v1"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True
        assert body["source"] == "openai-models"
        assert [m["id"] for m in body["models"]] == ["qwen3.5:4B", "gemma-4-e4b"]
        assert body["models"][0]["status"] == "loaded"
        assert body["models"][0]["context_length"] == 262144

        res_ollama = client.post(
            "/api/config/models",
            json={"provider": "ollama", "base_url": "http://localhost:11434"},
        )
        assert res_ollama.status_code == 200
        ol = res_ollama.json()
        assert ol["ok"] is True
        assert [m["id"] for m in ol["models"]] == ["qwen2.5-coder:7b", "llama3.1:8b"]

        cloud_settings = Settings(
            _env_file=None,
            llm_provider="openrouter",
            deployment_mode="cloud",
        )
        cloud_service = ConfigService(settings=cloud_settings, config_path=tmp_path / "c2.json")
        app.dependency_overrides[get_config_service] = lambda: cloud_service
        blocked = client.post(
            "/api/config/models",
            json={"provider": "openai", "base_url": "http://192.168.20.166:8080/v1"},
        )
        assert blocked.status_code == 200
        assert blocked.json()["ok"] is False
        assert blocked.json()["source"] == "validation"
    finally:
        app.dependency_overrides.pop(get_config_service, None)


def test_list_and_lookup_interview_sessions_respects_cloud_privacy(tmp_path: Path):
    cp = InterviewCheckpointer(db_path=str(tmp_path / "web_sessions.db"))
    cp.save_state(
        "sess-a",
        InterviewState(
            problem="url-shortener",
            turnCount=2,
            stage="HIGH_LEVEL",
            messages=[ChatMessage(role="user", sender="candidate", content="Use Base62.")],
        ),
    )
    cp.save_state(
        "sess-b",
        InterviewState(
            problem="rate-limiter",
            turnCount=9,
            stage="WRAP_UP",
            finalScorecard=ScorecardResult(total_score=88, belt="blue"),
            messages=[ChatMessage(role="user", sender="candidate", content="Sliding window.")],
        ),
    )
    svc = InterviewService(checkpointer=cp)

    local_cfg = Settings(_env_file=None, deployment_mode="local")
    cloud_cfg = Settings(
        _env_file=None, deployment_mode="cloud", auth_jwt_secret="test-secret"
    )
    guest_headers = {
        "Authorization": "Bearer "
        + create_guest_token(
            guest_id="cloud-guest", secret="test-secret", ttl_seconds=900
        )
    }

    app.dependency_overrides[get_interview_service] = lambda: svc
    app.dependency_overrides[get_settings] = lambda: local_cfg
    try:
        local_list = client.get("/interview/sessions")
        assert local_list.status_code == 200
        local_ids = {s["session_id"] for s in local_list.json()["sessions"]}
        assert local_ids == {"sess-a", "sess-b"}

        # Cloud mode must NOT expose the global session list: no identity is a 403,
        # and an identity only sees sessions it owns (these legacy rows have no owner).
        app.dependency_overrides[get_settings] = lambda: cloud_cfg
        assert client.get("/interview/sessions").status_code == 403

        cloud_list = client.get("/interview/sessions", headers=guest_headers)
        assert cloud_list.status_code == 200
        assert cloud_list.json()["sessions"] == []

        cloud_lookup = client.post(
            "/interview/sessions/lookup",
            headers=guest_headers,
            json={"session_ids": ["sess-b", "nonexistent"]},
        )
        assert cloud_lookup.status_code == 200
        assert cloud_lookup.json()["sessions"] == []
    finally:
        app.dependency_overrides.pop(get_interview_service, None)
        app.dependency_overrides.pop(get_settings, None)
