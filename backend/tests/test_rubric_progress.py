"""Issue #33: the session payload exposes the canonical coverage checklist.

The UI needs every deep-dive topic up front, not just the ones already covered, so
it can show outstanding items before wrap-up.
"""

from __future__ import annotations

from pathlib import Path

from designdojo.config import Settings
from designdojo.constants.architecture import CORE_COVERAGE_TOPICS
from designdojo.core.dependencies import (
    get_checkpointer,
    get_interview_service,
    get_settings,
    get_trace_store,
)
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.main import create_app
from designdojo.observability.store import LocalTraceStore
from designdojo.services.interview_service import InterviewService
from fastapi.testclient import TestClient

EXPECTED_TOPICS = list(CORE_COVERAGE_TOPICS)


def _env(tmp_path: Path) -> TestClient:
    cfg = Settings(
        _env_file=None,
        deployment_mode="local",
        llm_provider="mock",
        jev_mode="off",
    )
    chk = InterviewCheckpointer(db_path=str(tmp_path / "rubric.db"))
    traces = LocalTraceStore(db_path=str(tmp_path / "traces.db"))
    service = InterviewService(checkpointer=chk, trace_store=traces)
    app = create_app(custom_settings=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_checkpointer] = lambda: chk
    app.dependency_overrides[get_interview_service] = lambda: service
    app.dependency_overrides[get_trace_store] = lambda: traces
    return TestClient(app)


def test_start_and_session_expose_full_coverage_checklist(tmp_path: Path) -> None:
    client = _env(tmp_path)

    res = client.post("/interview/start", json={"problem": "url-shortener"})
    assert res.status_code == 200, res.text
    body = res.json()
    session_id = body["session_id"]

    assert body["state"]["coverage_topics"] == EXPECTED_TOPICS
    assert body["state"]["coverage"] == {}

    session = client.get(f"/interview/{session_id}")
    assert session.status_code == 200, session.text
    assert session.json()["state"]["coverage_topics"] == EXPECTED_TOPICS


def test_checkpoint_without_the_field_still_loads(tmp_path: Path) -> None:
    """Older persisted states predate `coverage_topics`; the default backfills it."""

    from designdojo.models.state import InterviewState

    state = InterviewState.model_validate({"problem": "url-shortener"})
    assert state.coverage_topics == EXPECTED_TOPICS


def test_seeded_demo_session_exposes_full_coverage_checklist(tmp_path: Path) -> None:
    """Demo fixtures are frozen snapshots without `coverage_topics`, but the Rubric
    tab must still show the canonical checklist before Turn 1 is sent."""

    client = _env(tmp_path)

    res = client.post(
        "/interview/start", json={"problem": "url-shortener", "demo_stage": "deep_dive"}
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["state"]["coverage_topics"] == EXPECTED_TOPICS

    session = client.get(f"/interview/{body['session_id']}")
    assert session.status_code == 200, session.text
    assert session.json()["state"]["coverage_topics"] == EXPECTED_TOPICS
