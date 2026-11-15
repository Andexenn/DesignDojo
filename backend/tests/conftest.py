from __future__ import annotations

import os
import sys
from pathlib import Path

# Add backend/src to sys.path so designdojo is discoverable
src_dir = Path(__file__).resolve().parent.parent / "src"
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

import pytest

# Ensure all test runs default to mock provider unless explicitly configured
if not os.environ.get("DESIGNDOJO_LIVE_TEST"):
    os.environ["LLM_PROVIDER"] = "mock"

from designdojo.config import settings  # noqa: E402
from designdojo.llm.client import get_llm_client  # noqa: E402


@pytest.fixture(autouse=True)
def default_mock_llm():
    """Ensures settings uses mock provider during unit tests unless intentionally tested."""
    orig_provider = settings.llm_provider
    if not os.environ.get("DESIGNDOJO_LIVE_TEST"):
        settings.llm_provider = "mock"
        try:
            from designdojo.graph.analyst import analyst_node
            analyst_node.llm = get_llm_client("mock")
        except Exception:
            pass
    yield
    settings.llm_provider = orig_provider
