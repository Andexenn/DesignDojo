from __future__ import annotations

import pytest
from designdojo.llm.client import UniversalLLMClient, _normalize_usage, _strip_thinking_blocks


def test_normalize_usage_openai_format():
    """Validates normalization from prompt_tokens/completion_tokens."""
    raw = {"prompt_tokens": 150, "completion_tokens": 50, "total_tokens": 200}
    norm = _normalize_usage(raw)
    assert norm["prompt_tokens"] == 150
    assert norm["completion_tokens"] == 50
    assert norm["total_tokens"] == 200


def test_normalize_usage_anthropic_format():
    """Validates normalization from input_tokens/output_tokens."""
    raw = {"input_tokens": 120, "output_tokens": 80}
    norm = _normalize_usage(raw)
    assert norm["prompt_tokens"] == 120
    assert norm["completion_tokens"] == 80
    assert norm["total_tokens"] == 200


def test_universal_llm_client_mock_explicit_opt_in():
    """Verifies that mock mode is functional when explicitly requested."""
    client = UniversalLLMClient(provider="mock")
    assert client.provider == "mock"
    resp = client.generate([{"role": "user", "content": "What database should I use?"}])
    assert resp.provider == "mock"
    assert "candidate holds the brush" in resp.content.lower() or "decide" in resp.content.lower()


def test_universal_llm_client_raises_on_missing_key_for_real_provider():
    """Claude Review Bug 1: Real cloud providers must raise, never silently fall back to mock."""
    client = UniversalLLMClient(
        provider="openai",
        api_key="",
        base_url="https://api.openai.com/v1",
    )
    with pytest.raises(ValueError, match="API key missing"):
        client.generate([{"role": "user", "content": "Hello"}])


def test_universal_llm_client_ollama_zero_key():
    """Claude Review §11.2: Ollama works with zero key and points to localhost."""
    client = UniversalLLMClient(provider="ollama")
    assert client.provider == "ollama"
    assert "11434" in client.base_url
    assert client.api_key == "ollama"


def test_anthropic_prompt_caching_emits_ephemeral_cache_control(monkeypatch):
    """Anthropic calls wrap the static system prompt with ephemeral cache_control."""
    from designdojo import config as config_mod

    captured: dict = {}

    class _FakeResp:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return {
                "content": [{"text": "What read/write ratio do you expect?"}],
                "model": "claude-3-5-sonnet-20241022",
                "usage": {"input_tokens": 120, "output_tokens": 12},
            }

    class _FakeHttpxClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def post(self, endpoint, headers=None, json=None):
            captured["endpoint"] = endpoint
            captured["payload"] = json
            return _FakeResp()

    monkeypatch.setattr("designdojo.llm.client.httpx.Client", _FakeHttpxClient)
    monkeypatch.setattr(config_mod.settings, "llm_enable_prompt_caching", True)

    client = UniversalLLMClient(provider="anthropic", api_key="sk-ant-test")
    resp = client.generate(
        messages=[{"role": "user", "content": "Hello"}],
        system_prompt="STATIC SYSTEM PREFIX",
    )
    assert resp.provider == "anthropic"
    assert captured["payload"]["system"] == [
        {
            "type": "text",
            "text": "STATIC SYSTEM PREFIX",
            "cache_control": {"type": "ephemeral"},
        }
    ]


def test_mock_response_unwraps_candidate_message_from_volatile_turn_tail():
    """Mock client inspects only the candidate message, ignoring whiteboard keywords in tail."""
    client = UniversalLLMClient(provider="mock")
    wrapped = (
        "### CURRENT TURN STATE\n"
        "- Whiteboard Snapshot: Load Balancer -> Redis -> Postgres\n\n"
        "### CANDIDATE MESSAGE\n"
        "We have requirements locked down. Ready for high-level architecture."
    )
    resp = client.generate([{"role": "user", "content": wrapped}])
    assert "established" in resp.content.lower() or "high-level" in resp.content.lower()


def test_strip_thinking_blocks_and_qwen3_disable_thinking_payload():
    """Qwen3/Qwen3.5 on self-hosted llama-server disables thinking and strips <think> tags."""
    assert _strip_thinking_blocks("<think>internal plan</think>\nFinal answer.") == "Final answer."
    assert _strip_thinking_blocks("<think>truncated reasoning") == ""

    self_hosted = UniversalLLMClient(
        provider="openai",
        api_key="dummy",
        base_url="http://192.168.20.166:8080/v1",
        model="qwen3.5:4b",
    )
    _, _, payload_self = self_hosted._build_openai_request(
        [{"role": "user", "content": "hi"}], temperature=0.0, max_tokens=100
    )
    assert payload_self.get("chat_template_kwargs") == {"enable_thinking": False}

    official_openai = UniversalLLMClient(
        provider="openai",
        api_key="sk-test",
        base_url="https://api.openai.com/v1",
        model="gpt-4o-mini",
    )
    _, _, payload_official = official_openai._build_openai_request(
        [{"role": "user", "content": "hi"}], temperature=0.0, max_tokens=100
    )
    assert "chat_template_kwargs" not in payload_official

    thinking_allowed = UniversalLLMClient(
        provider="openai",
        api_key="dummy",
        base_url="http://192.168.20.166:8080/v1",
        model="gemma-4-e4b",
        disable_thinking=False,
    )
    _, _, payload_allowed = thinking_allowed._build_openai_request(
        [{"role": "user", "content": "hi"}], temperature=0.0, max_tokens=100
    )
    assert "chat_template_kwargs" not in payload_allowed
