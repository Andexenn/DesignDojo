"""Issue #36: rename and pin sessions so the sidebar survives reloads and devices."""

from __future__ import annotations

from pathlib import Path

from designdojo.config import Settings
from designdojo.core.dependencies import (
    get_checkpointer,
    get_interview_service,
    get_settings,
    get_trace_store,
)
from designdojo.core.migrations import DEFAULT_MIGRATIONS_DIR, discover_migrations
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.main import create_app
from designdojo.observability.store import LocalTraceStore
from designdojo.services.interview_service import InterviewService
from fastapi.testclient import TestClient


def _env(tmp_path: Path) -> TestClient:
    cfg = Settings(
        _env_file=None,
        deployment_mode="local",
        llm_provider="mock",
        jev_mode="off",
    )
    chk = InterviewCheckpointer(db_path=str(tmp_path / "metadata.db"))
    traces = LocalTraceStore(db_path=str(tmp_path / "traces.db"))
    service = InterviewService(checkpointer=chk, trace_store=traces)
    app = create_app(custom_settings=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_checkpointer] = lambda: chk
    app.dependency_overrides[get_interview_service] = lambda: service
    app.dependency_overrides[get_trace_store] = lambda: traces
    return TestClient(app)


def _start(client: TestClient) -> str:
    res = client.post("/interview/start", json={"problem": "url-shortener"})
    assert res.status_code == 200, res.text
    return res.json()["session_id"]


def _sessions(client: TestClient) -> list[dict]:
    res = client.get("/interview/sessions")
    assert res.status_code == 200, res.text
    return res.json()["sessions"]


def test_rename_persists_and_falls_back_to_the_kata_title(tmp_path: Path) -> None:
    client = _env(tmp_path)
    session_id = _start(client)
    kata_title = _sessions(client)[0]["title"]

    renamed = client.patch(
        f"/interview/{session_id}",
        json={"title": "  Scaling the short-link service  "},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "Scaling the short-link service"

    listed = next(s for s in _sessions(client) if s["session_id"] == session_id)
    assert listed["title"] == "Scaling the short-link service"

    reset = client.patch(f"/interview/{session_id}", json={"title": None})
    assert reset.status_code == 200, reset.text
    assert reset.json()["title"] == kata_title


def test_pinning_moves_a_session_to_the_top(tmp_path: Path) -> None:
    client = _env(tmp_path)
    older = _start(client)
    newer = _start(client)

    # The newer session is first before pinning.
    assert _sessions(client)[0]["session_id"] == newer

    pinned = client.patch(f"/interview/{older}", json={"pinned": True})
    assert pinned.status_code == 200, pinned.text
    assert pinned.json()["pinned"] is True
    assert _sessions(client)[0]["session_id"] == older

    unpinned = client.patch(f"/interview/{older}", json={"pinned": False})
    assert unpinned.status_code == 200, unpinned.text
    assert _sessions(client)[0]["session_id"] == newer


def test_metadata_update_rejects_empty_and_overlong_input(tmp_path: Path) -> None:
    client = _env(tmp_path)
    session_id = _start(client)

    empty = client.patch(f"/interview/{session_id}", json={})
    assert empty.status_code == 400

    overlong = client.patch(
        f"/interview/{session_id}",
        json={"title": "x" * 200},
    )
    assert overlong.status_code == 422

    missing = client.patch(
        "/interview/00000000-0000-0000-0000-000000000000",
        json={"pinned": True},
    )
    assert missing.status_code == 404


def test_session_metadata_migration_is_additive() -> None:
    migration = next(
        m
        for m in discover_migrations(DEFAULT_MIGRATIONS_DIR)
        if m.script_name.endswith("__add_session_metadata.sql")
    )
    sql = migration.sql_text

    assert "display_title VARCHAR(160) NULL" in sql
    assert "pinned TINYINT NOT NULL DEFAULT 0" in sql
    assert "information_schema.COLUMNS" in sql
