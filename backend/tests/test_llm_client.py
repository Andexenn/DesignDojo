from __future__ import annotations

import pytest

from designdojo.llm.client import UniversalLLMClient, _normalize_usage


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
    """Claude Review Bug 1: Real providers must raise, never silently fall back to mock."""
    client = UniversalLLMClient(provider="openai", api_key="")
    with pytest.raises(ValueError, match="API key missing"):
        client.generate([{"role": "user", "content": "Hello"}])


def test_universal_llm_client_ollama_zero_key():
    """Claude Review §11.2: Ollama works with zero key and points to localhost."""
    client = UniversalLLMClient(provider="ollama")
    assert client.provider == "ollama"
    assert "11434" in client.base_url
    assert client.api_key == "ollama"
