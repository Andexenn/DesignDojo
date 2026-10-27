from __future__ import annotations

import os

import pytest

# Ensure all test runs default to mock provider unless explicitly configured
os.environ.setdefault("LLM_PROVIDER", "mock")

from app.config import settings  # noqa: E402


@pytest.fixture(autouse=True)
def default_mock_llm():
    """Ensures settings uses mock provider during unit tests unless intentionally tested."""
    orig_provider = settings.llm_provider
    if not os.environ.get("DESIGNDOJO_LIVE_TEST"):
        settings.llm_provider = "mock"
    yield
    settings.llm_provider = orig_provider
