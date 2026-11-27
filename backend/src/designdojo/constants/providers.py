"""Default LLM provider model IDs and API base URLs."""

from __future__ import annotations

# Single source of truth for per-provider default model and API base URL.
PROVIDER_DEFAULTS: dict[str, dict[str, str]] = {
    "openrouter": {
        "model": "openai/gpt-4o-mini",
        "base_url": "https://openrouter.ai/api/v1",
    },
    "openai": {
        "model": "gpt-4o-mini",
        "base_url": "https://api.openai.com/v1",
    },
    "anthropic": {
        "model": "claude-3-5-sonnet-20241022",
        "base_url": "https://api.anthropic.com/v1",
    },
    "gemini": {
        "model": "gemini-1.5-flash",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
    },
    "groq": {
        "model": "llama-3.3-70b-versatile",
        "base_url": "https://api.groq.com/openai/v1",
    },
    "ollama": {
        "model": "qwen2.5-coder:7b",
        "base_url": "http://localhost:11434",
    },
    "mock": {
        "model": "mock-analyst",
        "base_url": "",
    },
}
