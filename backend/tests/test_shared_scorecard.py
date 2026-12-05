"""Issue #38: a share token grants read-only access to exactly one scorecard."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from designdojo.config import Settings
from designdojo.core.auth import create_access_token
from designdojo.core.dependencies import (
    get_checkpointer,
    get_interview_service,
    get_settings,
)
from designdojo.core.rate_limiter import free_tier_rate_limiter
from designdojo.core.session_access import new_share_token
from designdojo.core.usage_store import UsageStore
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.main import create_app
from designdojo.models.state import (
    EvidenceItem,
    ScorecardDimension,
    ScorecardResult,
)
from designdojo.services.interview_service import InterviewService
from fastapi.testclient import TestClient

SECRET = "shared-scorecard-secret"  # noqa: S105 - test-only signing secret


def _user(user_id: str) -> dict[str, str]:
    token = create_access_token(user_id=user_id, secret=SECRET, ttl_seconds=900)
    return {"Authorization": f"Bearer {token}"}


def _env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, InterviewCheckpointer]:
    cfg = Settings(
        _env_file=None,
        deployment_mode="cloud",
        auth_enabled=True,
        auth_jwt_secret=SECRET,
        llm_provider="mock",
        jev_mode="off",
        free_tier_turns_per_hour=1000,
        free_tier_sessions_per_hour=1000,
    )
    chk = InterviewCheckpointer(db_path=str(tmp_path / "share.db"))
    service = InterviewService(checkpointer=chk)
    app = create_app(custom_settings=cfg)
    app.state.interview_service = service
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_checkpointer] = lambda: chk
    app.dependency_overrides[get_interview_service] = lambda: service
    monkeypatch.setattr(
        free_tier_rate_limiter,
        "store",
        UsageStore(db_path=str(tmp_path / "usage.db")),
    )
    free_tier_rate_limiter.reset()
    return TestClient(app), chk


def _start(client: TestClient, user_id: str) -> str:
    response = client.post(
        "/interview/start",
        headers=_user(user_id),
        json={"problem": "url-shortener"},
    )
    assert response.status_code == 200, response.text
    return response.json()["session_id"]


def _finish(chk: InterviewCheckpointer, session_id: str, *, score: int, belt: str) -> None:
    state = chk.get_latest_state(session_id)
    assert state is not None
    state.stage = "WRAP_UP"
    state.finalScorecard = ScorecardResult(
        total_score=score,
        belt=belt,
        status="complete",
        dimensions={
            "scalability": ScorecardDimension(score=4, weight=25, feedback="Solid sharding."),
            "reliability": ScorecardDimension(score=3, weight=25, feedback="Add failover."),
        },
        evidence=[
            EvidenceItem(rubric="scalability", quote="We shard by short code.", turn=4),
        ],
        strengths=["Clear capacity math"],
        weaknesses=["No cache invalidation story"],
    )
    chk.save_state(session_id, state)


def _share(client: TestClient, session_id: str, user_id: str) -> str:
    response = client.post(f"/interview/{session_id}/share", headers=_user(user_id))
    assert response.status_code == 200, response.text
    return response.json()["share_token"]


def test_share_token_returns_only_the_finished_scorecard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, chk = _env(tmp_path, monkeypatch)
    sid = _start(client, "user-a")
    _finish(chk, sid, score=82, belt="green")
    token = _share(client, sid, "user-a")

    response = client.get(f"/interview/shared/{token}")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["kata"] == "url-shortener"
    assert body["title"] == "Design a URL Shortener (TinyURL / Bitly)"
    assert body["belt"] == "green"
    assert body["total_score"] == 82
    assert body["dimensions"]["scalability"]["score"] == 4
    assert body["evidence"][0]["rubric"] == "scalability"
    assert body["strengths"] == ["Clear capacity math"]

    # A public scorecard never leaks the session, transcript, traces or model metadata.
    for leaked in (
        "session_id",
        "messages",
        "route",
        "app_version",
        "problem_hash",
        "owner_user_id",
        "guest_id",
    ):
        assert leaked not in body


def test_token_grants_access_to_exactly_one_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, chk = _env(tmp_path, monkeypatch)
    sid_a = _start(client, "user-a")
    sid_b = _start(client, "user-b")
    _finish(chk, sid_a, score=82, belt="green")
    _finish(chk, sid_b, score=55, belt="blue")
    token_a = _share(client, sid_a, "user-a")
    token_b = _share(client, sid_b, "user-b")

    a = client.get(f"/interview/shared/{token_a}").json()
    b = client.get(f"/interview/shared/{token_b}").json()

    assert a["total_score"] == 82
    assert b["total_score"] == 55
    assert a["kata"] == "url-shortener"
    assert "URL Shortener" in a["title"]


def test_revoked_and_expired_tokens_are_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, chk = _env(tmp_path, monkeypatch)
    sid = _start(client, "user-a")
    _finish(chk, sid, score=82, belt="green")

    token = _share(client, sid, "user-a")
    assert client.delete(f"/interview/{sid}/share", headers=_user("user-a")).status_code == 204
    assert client.get(f"/interview/shared/{token}").status_code == 404

    expired_plain, expired_hash = new_share_token()
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    assert chk.set_session_share(sid, token_hash=expired_hash, expires_at=past) == 1
    assert client.get(f"/interview/shared/{expired_plain}").status_code == 404
    assert client.get("/interview/shared/not-a-real-token").status_code == 404


def test_unfinished_session_has_no_public_scorecard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = _env(tmp_path, monkeypatch)
    sid = _start(client, "user-a")
    token = _share(client, sid, "user-a")

    response = client.get(f"/interview/shared/{token}")

    assert response.status_code == 409
    assert "not finished" in response.json()["detail"].lower()
