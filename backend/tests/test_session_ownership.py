"""Issue #16: prove session ownership isolation, guest identity and read-only sharing."""

from __future__ import annotations

import sqlite3
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from designdojo.config import Settings, settings
from designdojo.core.auth import (
    AuthTokenError,
    create_access_token,
    create_guest_token,
    decode_access_token,
)
from designdojo.core.dependencies import (
    get_auth_service,
    get_checkpointer,
    get_interview_service,
    get_settings,
    get_trace_store,
)
from designdojo.core.rate_limiter import free_tier_rate_limiter
from designdojo.core.session_access import SessionOwner, new_share_token
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.main import create_app
from designdojo.models.state import InterviewState
from designdojo.observability.models import Trace
from designdojo.observability.store import LocalTraceStore
from designdojo.services.auth_service import AuthService
from designdojo.services.auth_store import AuthStore
from designdojo.services.config_service import ConfigService
from designdojo.services.interview_service import InterviewService
from fastapi import FastAPI
from fastapi.testclient import TestClient

JWT_SECRET = "ownership-test-secret"  # noqa: S105 - test-only signing secret


@dataclass
class _Env:
    client: TestClient
    app: FastAPI
    cfg: Settings
    chk: InterviewCheckpointer
    traces: LocalTraceStore


def _build_env(tmp_path: Path, cfg: Settings) -> _Env:
    chk = InterviewCheckpointer(db_path=str(tmp_path / "interviews.db"))
    traces = LocalTraceStore(db_path=tmp_path / "traces.db")
    service = InterviewService(checkpointer=chk, trace_store=traces)
    app = create_app(custom_settings=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_checkpointer] = lambda: chk
    app.dependency_overrides[get_interview_service] = lambda: service
    app.dependency_overrides[get_trace_store] = lambda: traces
    return _Env(client=TestClient(app), app=app, cfg=cfg, chk=chk, traces=traces)


def _cloud_config(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "deployment_mode": "cloud",
        "llm_provider": "mock",
        "auth_enabled": True,
        "auth_jwt_secret": JWT_SECRET,
        "jev_mode": "off",
        "free_tier_sessions_per_hour": 1000,
        "free_tier_turns_per_hour": 1000,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture()
def cloud(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Env:
    free_tier_rate_limiter.reset()
    monkeypatch.setattr(settings, "auth_jwt_secret", JWT_SECRET)
    monkeypatch.setattr(settings, "auth_enabled", True)
    env = _build_env(tmp_path, _cloud_config())
    yield env
    env.client.close()
    free_tier_rate_limiter.reset()


def _user(user_id: str) -> dict[str, str]:
    token = create_access_token(user_id=user_id, secret=JWT_SECRET, ttl_seconds=900)
    return {"Authorization": f"Bearer {token}"}


def _start(env: _Env, headers: dict[str, str] | None = None) -> dict:
    response = env.client.post(
        "/interview/start",
        json={"problem": "url-shortener"},
        headers=headers or {},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_two_users_are_isolated_in_both_directions(cloud: _Env) -> None:
    session_a = _start(cloud, _user("user-a"))
    session_b = _start(cloud, _user("user-b"))
    sid_a = session_a["session_id"]
    sid_b = session_b["session_id"]

    assert session_a["guest_token"] is None
    assert cloud.chk.get_session_ownership(sid_a)["owner_user_id"] == "user-a"  # type: ignore[index]
    assert cloud.chk.get_session_ownership(sid_b)["owner_user_id"] == "user-b"  # type: ignore[index]

    denied = [
        ("get", f"/interview/{sid_a}", {}),
        ("post", "/interview/turn", {"json": {"session_id": sid_a, "user_message": "hi"}}),
        ("post", f"/interview/{sid_a}/compact", {}),
        ("delete", f"/interview/{sid_a}", {}),
        ("get", f"/api/traces?session_id={sid_a}", {}),
        ("post", f"/interview/{sid_a}/share", {}),
    ]
    for method, path, kwargs in denied:
        response = getattr(cloud.client, method)(path, headers=_user("user-b"), **kwargs)
        assert response.status_code == 403, (method, path, response.text)
        assert "not found" not in response.text.lower()

    # B's denied delete must not have removed A's session.
    assert cloud.client.get(f"/interview/{sid_a}", headers=_user("user-a")).status_code == 200
    assert cloud.client.get(f"/interview/{sid_b}", headers=_user("user-b")).status_code == 200
    assert cloud.client.get(f"/interview/{sid_b}", headers=_user("user-a")).status_code == 403


def test_guest_owns_only_sessions_created_with_its_token(cloud: _Env) -> None:
    first = _start(cloud)
    token = first["guest_token"]
    assert token
    guest_headers = {"Authorization": f"Bearer {token}"}

    assert (
        cloud.client.get(
            f"/interview/{first['session_id']}", headers=guest_headers
        ).status_code
        == 200
    )

    second = _start(cloud, guest_headers)
    first_owner = cloud.chk.get_session_ownership(first["session_id"])
    second_owner = cloud.chk.get_session_ownership(second["session_id"])
    assert first_owner is not None and second_owner is not None
    assert first_owner["guest_id"] == second_owner["guest_id"]
    assert first_owner["owner_user_id"] is None

    other = _start(cloud)
    other_headers = {"Authorization": f"Bearer {other['guest_token']}"}
    assert (
        cloud.client.get(
            f"/interview/{first['session_id']}", headers=other_headers
        ).status_code
        == 403
    )
    # No identity at all is also denied in cloud mode.
    assert cloud.client.get(f"/interview/{first['session_id']}").status_code == 403


def test_share_token_grants_read_only_access_to_exactly_one_session(cloud: _Env) -> None:
    session = _start(cloud, _user("user-a"))
    sid = session["session_id"]

    created = cloud.client.post(f"/interview/{sid}/share", headers=_user("user-a"))
    assert created.status_code == 200, created.text
    share_token = created.json()["share_token"]
    assert share_token

    assert cloud.client.get(f"/interview/{sid}?share_token={share_token}").status_code == 200
    assert cloud.client.get(f"/interview/{sid}").status_code == 403

    other = _start(cloud, _user("user-b"))
    assert cloud.client.get(
        f"/interview/{other['session_id']}?share_token={share_token}"
    ).status_code == 403

    # A share link never authorizes writes, trace reads or share management.
    assert cloud.client.post(
        "/interview/turn",
        json={"session_id": sid, "user_message": "hello"},
        headers={"Authorization": f"Bearer {share_token}"},
    ).status_code == 401
    assert cloud.client.post(
        f"/interview/{sid}/compact", params={"prune_checkpoints": "false"}
    ).status_code == 403
    assert cloud.client.delete(f"/interview/{sid}").status_code == 403
    assert (
        cloud.client.get(
            f"/api/traces?session_id={sid}&share_token={share_token}"
        ).status_code
        == 403
    )
    assert cloud.client.delete(f"/interview/{sid}/share").status_code == 403

    revoked = cloud.client.delete(f"/interview/{sid}/share", headers=_user("user-a"))
    assert revoked.status_code == 204
    assert cloud.client.get(f"/interview/{sid}?share_token={share_token}").status_code == 403


def test_expired_and_wrong_share_tokens_are_rejected(cloud: _Env) -> None:
    session = _start(cloud, _user("user-a"))
    sid = session["session_id"]
    plaintext, token_hash = new_share_token()
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    assert cloud.chk.set_session_share(sid, token_hash=token_hash, expires_at=past) == 1

    assert cloud.client.get(f"/interview/{sid}?share_token={plaintext}").status_code == 403
    assert cloud.client.get(f"/interview/{sid}?share_token=not-the-token").status_code == 403

    # A malformed bearer token is an explicit 401, never a silent anonymous downgrade.
    assert cloud.client.get(
        f"/interview/{sid}", headers={"Authorization": "Bearer garbage"}
    ).status_code == 401


def test_session_list_and_lookup_are_owner_scoped(cloud: _Env) -> None:
    sid_a = _start(cloud, _user("user-a"))["session_id"]
    sid_b = _start(cloud, _user("user-b"))["session_id"]

    lookup = cloud.client.post(
        "/interview/sessions/lookup",
        json={"session_ids": [sid_a, sid_b]},
        headers=_user("user-a"),
    )
    assert lookup.status_code == 200
    assert [item["session_id"] for item in lookup.json()["sessions"]] == [sid_a]

    listed = cloud.client.get("/interview/sessions", headers=_user("user-a"))
    assert listed.status_code == 200
    assert {item["session_id"] for item in listed.json()["sessions"]} == {sid_a}

    assert cloud.client.get("/interview/sessions").status_code == 403
    assert (
        cloud.client.post(
            "/interview/sessions/lookup", json={"session_ids": [sid_a]}
        ).status_code
        == 403
    )


def test_session_list_is_empty_for_a_new_account(cloud: _Env) -> None:
    listed = cloud.client.get("/interview/sessions", headers=_user("user-empty"))
    assert listed.status_code == 200
    assert listed.json() == {"sessions": []}


def test_session_list_is_recency_ordered_with_sidebar_fields(cloud: _Env) -> None:
    """Issue #18: the list is ordered by recency and carries what the sidebar renders."""
    first = _start(cloud, _user("user-a"))["session_id"]
    time.sleep(0.02)
    second = _start(cloud, _user("user-a"))["session_id"]

    listed = cloud.client.get("/interview/sessions", headers=_user("user-a"))
    assert listed.status_code == 200
    sessions = listed.json()["sessions"]
    assert [item["session_id"] for item in sessions] == [second, first]

    top = sessions[0]
    assert top["kata"] == "url-shortener"
    assert top["title"] == "Design a URL Shortener (TinyURL / Bitly)"
    assert top["stage"] == "CLARIFYING"
    assert top["updated_at"]
    assert "belt" in top


def test_second_device_reproduces_the_account_history(cloud: _Env) -> None:
    """A fresh client with the same account token sees the same owned history."""
    sid_a = _start(cloud, _user("user-a"))["session_id"]
    sid_b = _start(cloud, _user("user-b"))["session_id"]

    second_device = TestClient(cloud.app)
    listed = second_device.get("/interview/sessions", headers=_user("user-a"))
    assert listed.status_code == 200
    assert [item["session_id"] for item in listed.json()["sessions"]] == [sid_a]

    other_account = second_device.get("/interview/sessions", headers=_user("user-b"))
    assert [item["session_id"] for item in other_account.json()["sessions"]] == [sid_b]


def test_traces_are_scoped_to_owned_sessions(cloud: _Env) -> None:
    sid_a = _start(cloud, _user("user-a"))["session_id"]
    sid_b = _start(cloud, _user("user-b"))["session_id"]
    trace_a = Trace(session_id=sid_a, user_message="a", response_preview="a")
    trace_b = Trace(session_id=sid_b, user_message="b", response_preview="b")
    cloud.traces.save_trace(trace_a)
    cloud.traces.save_trace(trace_b)

    listed = cloud.client.get("/api/traces", headers=_user("user-a"))
    assert listed.status_code == 200
    assert [item["trace_id"] for item in listed.json()["traces"]] == [trace_a.trace_id]

    assert (
        cloud.client.get(
            f"/api/traces/{trace_a.trace_id}", headers=_user("user-a")
        ).status_code
        == 200
    )
    assert (
        cloud.client.get(
            f"/api/traces/{trace_b.trace_id}", headers=_user("user-a")
        ).status_code
        == 403
    )

    stats = cloud.client.get("/api/traces/stats", headers=_user("user-a")).json()
    assert stats["total_traces"] == 1

    cleared = cloud.client.delete("/api/traces", headers=_user("user-a"))
    assert cleared.status_code == 200
    assert cleared.json()["deleted_count"] == 1
    assert cloud.traces.get_trace(trace_b.trace_id) is not None


def test_unowned_legacy_session_is_denied_in_cloud(cloud: _Env) -> None:
    session_id = str(uuid.uuid4())
    cloud.chk.save_state(
        session_id,
        InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=1),
    )
    assert cloud.chk.get_session_ownership(session_id) is not None
    assert cloud.client.get(f"/interview/{session_id}", headers=_user("user-a")).status_code == 403


def test_delete_purges_checkpoints_idempotency_and_traces(cloud: _Env) -> None:
    session_id = _start(cloud, _user("user-a"))["session_id"]
    cloud.chk.save_idempotent_turn(session_id, "client-1", 2, "analyst", "answer")
    cloud.traces.save_trace(Trace(session_id=session_id))

    response = cloud.client.delete(f"/interview/{session_id}", headers=_user("user-a"))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["deleted_checkpoints"] >= 1
    assert body["deleted_idempotency"] == 1
    assert body["deleted_traces"] == 1
    assert body["status"] == "deleted"

    assert cloud.chk.get_latest_state(session_id) is None
    assert cloud.chk.get_session_ownership(session_id) is None
    assert cloud.chk.get_idempotent_turn(session_id, "client-1") is None
    assert cloud.traces.list_traces(session_id=session_id) == []


def test_ownership_survives_later_state_writes(tmp_path: Path) -> None:
    chk = InterviewCheckpointer(db_path=str(tmp_path / "upsert.db"))
    session_id = str(uuid.uuid4())
    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=1)
    chk.save_state(session_id, state, owner=SessionOwner("guest", "guest-1"))
    chk.save_state(session_id, state)

    ownership = chk.get_session_ownership(session_id)
    assert ownership is not None
    assert ownership["guest_id"] == "guest-1"


def test_existing_sqlite_sessions_table_is_upgraded_in_place(tmp_path: Path) -> None:
    """A pre-#16 SQLite database keeps its rows and gains nullable ownership columns."""
    db_path = tmp_path / "legacy.db"
    raw = sqlite3.connect(db_path)
    raw.execute(
        """
        CREATE TABLE interview_active_sessions (
            session_id TEXT PRIMARY KEY,
            problem TEXT NOT NULL,
            current_turn INTEGER NOT NULL,
            current_stage TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    raw.execute(
        "INSERT INTO interview_active_sessions VALUES (?, ?, ?, ?, ?)",
        ("legacy-session", "url-shortener", 1, "CLARIFYING", "2026-01-01T00:00:00+00:00"),
    )
    raw.commit()
    raw.close()

    chk = InterviewCheckpointer(db_path=str(db_path))
    ownership = chk.get_session_ownership("legacy-session")
    assert ownership == {
        "owner_user_id": None,
        "guest_id": None,
        "share_token_hash": None,
        "share_expires_at": None,
    }
    assert chk.list_session_ids_for_owner(SessionOwner("user", "user-a")) == []


def test_local_mode_stays_anonymous_and_single_tenant(tmp_path: Path) -> None:
    free_tier_rate_limiter.reset()
    env = _build_env(
        tmp_path,
        Settings(_env_file=None, deployment_mode="local", llm_provider="mock"),
    )
    try:
        started = _start(env)
        assert started["guest_token"] is None
        session_id = started["session_id"]
        assert env.chk.get_session_ownership(session_id)["guest_id"] is None  # type: ignore[index]
        assert env.client.get(f"/interview/{session_id}").status_code == 200
        assert env.client.get("/interview/sessions").status_code == 200
        assert env.client.delete(f"/interview/{session_id}").status_code == 200
    finally:
        env.client.close()


def test_local_mode_with_auth_enabled_enforces_ownership(tmp_path: Path) -> None:
    """A developer who turns auth on locally gets the same ownership rules as cloud."""
    free_tier_rate_limiter.reset()
    env = _build_env(
        tmp_path,
        Settings(
            _env_file=None,
            deployment_mode="local",
            llm_provider="mock",
            auth_enabled=True,
            auth_jwt_secret=JWT_SECRET,
        ),
    )
    try:
        started = _start(env)
        assert started["guest_token"]
        session_id = started["session_id"]
        assert env.client.get(f"/interview/{session_id}").status_code == 403
        guest_headers = {"Authorization": f"Bearer {started['guest_token']}"}
        assert (
            env.client.get(f"/interview/{session_id}", headers=guest_headers).status_code
            == 200
        )
    finally:
        env.client.close()
    free_tier_rate_limiter.reset()


def test_guest_token_cannot_authenticate_an_account() -> None:
    guest_token = create_guest_token(guest_id="guest-1", secret=JWT_SECRET, ttl_seconds=60)
    with pytest.raises(AuthTokenError):
        decode_access_token(guest_token, JWT_SECRET)


def test_cloud_mode_requires_a_jwt_secret() -> None:
    cfg = Settings(_env_file=None, deployment_mode="cloud", auth_jwt_secret="")
    with pytest.raises(RuntimeError, match="AUTH_JWT_SECRET"):
        _ = cfg.resolved_auth_jwt_secret


# ---------------------------------------------------------------------------
# #17 primitive: adopt guest sessions on sign-in (#19 needs this to keep the
# active interview after login).
# ---------------------------------------------------------------------------


def _auth_service(tmp_path: Path) -> AuthService:
    return AuthService(AuthStore(db_path=tmp_path / "auth.db"))


def test_guest_sessions_are_adopted_by_the_signing_in_user(
    cloud: _Env, tmp_path: Path
) -> None:
    auth = _auth_service(tmp_path)
    cloud.client.app.dependency_overrides[get_auth_service] = lambda: auth

    first = _start(cloud)
    guest_headers = {"Authorization": f"Bearer {first['guest_token']}"}
    second = _start(cloud, guest_headers)
    guest_token = first["guest_token"]

    tokens = auth.signup("claim@example.com", "password123", "Claimer")
    user = auth.me(tokens.access_token)
    user_headers = {"Authorization": f"Bearer {tokens.access_token}"}

    claim = cloud.client.post(
        "/auth/claim-guest",
        json={"guest_token": guest_token},
        headers=user_headers,
    )
    assert claim.status_code == 200, claim.text
    assert claim.json()["claimed"] == 2

    for session_id in (first["session_id"], second["session_id"]):
        ownership = cloud.chk.get_session_ownership(session_id)
        assert ownership is not None
        assert ownership["owner_user_id"] == user["user_id"]
        assert ownership["guest_id"] is None
        assert (
            cloud.client.get(f"/interview/{session_id}", headers=user_headers).status_code
            == 200
        )
        assert (
            cloud.client.get(f"/interview/{session_id}", headers=guest_headers).status_code
            == 403
        )

    listed = cloud.client.get("/interview/sessions", headers=user_headers)
    assert {item["session_id"] for item in listed.json()["sessions"]} == {
        first["session_id"],
        second["session_id"],
    }

    # Idempotent: retrying adopts nothing new and keeps the same owner.
    retry = cloud.client.post(
        "/auth/claim-guest",
        json={"guest_token": guest_token},
        headers=user_headers,
    )
    assert retry.status_code == 200
    assert retry.json()["claimed"] == 0
    assert cloud.chk.get_session_ownership(first["session_id"])["owner_user_id"] == user["user_id"]  # type: ignore[index]


def test_claim_cannot_take_a_session_already_owned_by_someone_else(
    cloud: _Env, tmp_path: Path
) -> None:
    auth = _auth_service(tmp_path)
    cloud.client.app.dependency_overrides[get_auth_service] = lambda: auth

    guest = _start(cloud)
    owner_tokens = auth.signup("owner@example.com", "password123", "Owner")
    owner_headers = {"Authorization": f"Bearer {owner_tokens.access_token}"}
    assert (
        cloud.client.post(
            "/auth/claim-guest",
            json={"guest_token": guest["guest_token"]},
            headers=owner_headers,
        ).json()["claimed"]
        == 1
    )

    thief_tokens = auth.signup("thief@example.com", "password123", "Thief")
    thief_headers = {"Authorization": f"Bearer {thief_tokens.access_token}"}
    retry = cloud.client.post(
        "/auth/claim-guest",
        json={"guest_token": guest["guest_token"]},
        headers=thief_headers,
    )
    assert retry.status_code == 200
    assert retry.json()["claimed"] == 0
    assert (
        cloud.client.get(f"/interview/{guest['session_id']}", headers=thief_headers).status_code
        == 403
    )
    assert (
        cloud.client.get(f"/interview/{guest['session_id']}", headers=owner_headers).status_code
        == 200
    )


def test_claim_rejects_missing_or_wrong_identity_tokens(
    cloud: _Env, tmp_path: Path
) -> None:
    auth = _auth_service(tmp_path)
    cloud.client.app.dependency_overrides[get_auth_service] = lambda: auth
    guest = _start(cloud)
    tokens = auth.signup("claim2@example.com", "password123")
    user_headers = {"Authorization": f"Bearer {tokens.access_token}"}

    assert (
        cloud.client.post(
            "/auth/claim-guest", json={"guest_token": guest["guest_token"]}
        ).status_code
        == 401
    )
    assert (
        cloud.client.post(
            "/auth/claim-guest",
            json={"guest_token": "not-a-real-token-value"},
            headers=user_headers,
        ).status_code
        == 401
    )
    # An access token is not a guest token, even with a valid user bearer.
    assert (
        cloud.client.post(
            "/auth/claim-guest",
            json={"guest_token": tokens.access_token},
            headers=user_headers,
        ).status_code
        == 401
    )


def test_capabilities_advertise_whether_accounts_are_enabled(tmp_path: Path) -> None:
    cloud_cfg = _cloud_config()
    local_cfg = Settings(_env_file=None, deployment_mode="local", llm_provider="mock")
    cloud_caps = ConfigService(
        settings=cloud_cfg, config_path=tmp_path / "cloud.json"
    ).get_capabilities()
    local_caps = ConfigService(
        settings=local_cfg, config_path=tmp_path / "local.json"
    ).get_capabilities()
    assert cloud_caps.auth_enabled is True
    assert local_caps.auth_enabled is False


def test_guest_cannot_browse_history_or_traces(cloud: _Env) -> None:
    """History and traces are account-only; a guest token is not enough."""
    started = _start(cloud)
    guest = {"Authorization": f"Bearer {started['guest_token']}"}

    assert cloud.client.get("/interview/sessions", headers=guest).status_code == 403
    assert (
        cloud.client.post(
            "/interview/sessions/lookup",
            json={"session_ids": [started["session_id"]]},
            headers=guest,
        ).status_code
        == 403
    )
    assert cloud.client.get("/api/traces", headers=guest).status_code == 403
    assert cloud.client.get("/api/traces/stats", headers=guest).status_code == 403

    user = _user("user-history")
    own = _start(cloud, headers=user)
    listed = cloud.client.get("/interview/sessions", headers=user)
    assert listed.status_code == 200
    assert own["session_id"] in {item["session_id"] for item in listed.json()["sessions"]}
    assert cloud.client.get("/api/traces", headers=user).status_code == 200
