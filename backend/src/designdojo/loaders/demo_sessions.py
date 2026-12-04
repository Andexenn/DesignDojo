"""Demo-only session seeding from the frozen eval fixtures.

A demo session starts at a chosen fixture stage so a presenter can jump straight
to the scorecard. Demo state never feeds the real interview gates: it is copied
from immutable fixture snapshots and marked with ``demo_stage`` in the state.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from designdojo.config import settings

DEMO_STAGES = ("mid_clarifying", "requirements_complete", "deep_dive", "wrap_ready")

STAGE_FIXTURES: dict[str, str] = {
    "mid_clarifying": "state_mid_clarifying",
    "requirements_complete": "state_requirements_complete",
    "deep_dive": "state_deep_dive",
    "wrap_ready": "state_wrap_ready",
}

PACKAGED_DEMO_STATES_PATH = Path(__file__).resolve().parent.parent / "data" / "demo_states.json"


def _resolve_path() -> Path:
    configured = (getattr(settings, "demo_states_path", "") or "").strip()
    if configured:
        return Path(configured).expanduser()
    return PACKAGED_DEMO_STATES_PATH


def _load_fixtures() -> list[dict[str, Any]]:
    path = _resolve_path()
    with open(path, encoding="utf-8") as f:
        payload = json.load(f)
    fixtures = payload.get("fixtures") if isinstance(payload, dict) else None
    if not isinstance(fixtures, list):
        raise ValueError(f"Malformed demo states file: {path}")
    return fixtures


def list_demo_stages() -> list[str]:
    """Returns the supported demo stage names in display order."""
    return list(DEMO_STAGES)


def load_demo_state(stage: str) -> dict[str, Any]:
    """Loads the frozen InterviewState snapshot for ``stage``.

    Raises ``ValueError`` for an unknown stage or a missing fixture.
    """
    fixture_id = STAGE_FIXTURES.get(stage)
    if fixture_id is None:
        raise ValueError(
            f"Unknown demo stage '{stage}'. Available stages: {', '.join(DEMO_STAGES)}."
        )
    for fixture in _load_fixtures():
        if fixture.get("fixture_id") == fixture_id:
            state = fixture.get("state")
            if isinstance(state, dict):
                return json.loads(json.dumps(state))
            break
    raise ValueError(f"Demo fixture '{fixture_id}' not found for stage '{stage}'.")
