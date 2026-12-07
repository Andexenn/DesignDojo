from __future__ import annotations

from pathlib import Path

import pytest
from designdojo.config import settings
from designdojo.core.auth import (
    AuthTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from designdojo.core.dependencies import get_auth_service
from designdojo.core.rate_limiter import free_tier_rate_limiter
from designdojo.core.usage_store import UsageStore
from designdojo.main import app
from designdojo.services.auth_service import AuthError, AuthService
from designdojo.services.auth_store import AuthStore
from fastapi.testclient import TestClient


def _service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AuthService:
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "auth_jwt_secret", "test-secret")
    return AuthService(AuthStore(db_path=tmp_path / "auth.db"))


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("correct horse battery staple")
    assert hashed.startswith("scrypt$")
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("wrong password", hashed)
    assert not verify_password("correct horse battery staple", "not-a-hash")


def test_access_token_roundtrip_and_expiry() -> None:
    token = create_access_token(user_id="u1", secret="s", ttl_seconds=60, now=1000)
    assert decode_access_token(token, "s", now=1010)["sub"] == "u1"
    with pytest.raises(AuthTokenError):
        decode_access_token(token, "s", now=1061)
    with pytest.raises(AuthTokenError):
        decode_access_token(token, "wrong-secret", now=1010)


def test_signup_login_and_me(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = _service(tmp_path, monkeypatch)

    pair = service.signup("User@Example.com", "password123", "User")
    assert pair.access_token
    assert pair.refresh_token
    user = service.me(pair.access_token)
    assert user["email"] == "user@example.com"

    login_pair = service.login("user@example.com", "password123")
    assert login_pair.access_token


def test_duplicate_email_is_case_insensitive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = _service(tmp_path, monkeypatch)
    service.signup("a@example.com", "password123")
    with pytest.raises(AuthError) as exc:
        service.signup("A@Example.com", "password123")
    assert exc.value.status_code == 409


def test_refresh_rotation_reuse_revokes_family(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = _service(tmp_path, monkeypatch)
    pair = service.signup("a@example.com", "password123")

    rotated = service.refresh(pair.refresh_token)
    assert rotated.refresh_token != pair.refresh_token

    with pytest.raises(AuthError):
        service.refresh(pair.refresh_token)  # replay of the rotated token
    with pytest.raises(AuthError):
        service.refresh(rotated.refresh_token)  # family must be revoked


def test_logout_revokes_refresh_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = _service(tmp_path, monkeypatch)
    pair = service.signup("a@example.com", "password123")
    service.logout(pair.refresh_token)
    with pytest.raises(AuthError):
        service.refresh(pair.refresh_token)


def test_cloud_auth_rate_limit_allows_flow_and_returns_429(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cloud ``/auth/*`` must price attempts via the durable store, not 500 on it."""
    service = _service(tmp_path, monkeypatch)
    monkeypatch.setattr(settings, "deployment_mode", "cloud")
    monkeypatch.setattr(settings, "auth_rate_limit_per_hour", 3)
    monkeypatch.setattr(
        free_tier_rate_limiter,
        "store",
        UsageStore(db_path=tmp_path / "usage.db"),
    )
    app.dependency_overrides[get_auth_service] = lambda: service
    credentials = {"email": "cloud@y.com", "password": "password123"}
    try:
        with TestClient(app) as client:
            signup = client.post("/auth/signup", json=credentials)
            assert signup.status_code == 201

            login = client.post("/auth/login", json=credentials)
            assert login.status_code == 200

            refreshed = client.post(
                "/auth/refresh",
                json={"refresh_token": login.json()["refresh_token"]},
            )
            assert refreshed.status_code == 200

            limited = client.post("/auth/login", json=credentials)
            assert limited.status_code == 429
            assert limited.headers["X-RateLimit-Limit"] == "3"
            assert limited.headers["X-RateLimit-Remaining"] == "0"
            assert "Retry-After" in limited.headers
            body = limited.json()
            assert body["code"] == "RATE_LIMITED"
            assert body["dimension"] == "auth"
            assert "Bring Your Own Key" not in body["detail"]
    finally:
        app.dependency_overrides.clear()

    # Auth attempts live under their own period key, so interview counters stay at 0.
    assert free_tier_rate_limiter.snapshot(subject="ip:testclient").turns_used == 0


def test_cloud_auth_pacer_limits_burst_below_hourly_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Auth GCRA pacer blocks bursts before hitting the larger hourly quota."""
    service = _service(tmp_path, monkeypatch)
    monkeypatch.setattr(settings, "deployment_mode", "cloud")
    monkeypatch.setattr(settings, "auth_rate_limit_per_hour", 30)
    monkeypatch.setattr(settings, "auth_rate_limit_burst", 2)
    monkeypatch.setattr(settings, "auth_rate_limit_interval_seconds", 20.0)
    store = UsageStore(db_path=tmp_path / "usage.db")
    monkeypatch.setattr(free_tier_rate_limiter, "store", store)
    app.dependency_overrides[get_auth_service] = lambda: service
    credentials = {"email": "paced@y.com", "password": "password123"}
    try:
        with TestClient(app) as client:
            assert client.post("/auth/signup", json=credentials).status_code == 201
            assert client.post("/auth/login", json=credentials).status_code == 200

            paced = client.post("/auth/login", json=credentials)
            assert paced.status_code == 429
            assert paced.headers["X-RateLimit-Limit"] == "2"
            assert paced.headers["X-RateLimit-Remaining"] == "0"
            assert int(paced.headers["Retry-After"]) > 0
            body = paced.json()
            assert body["code"] == "RATE_LIMITED"
            assert body["dimension"] == "auth"
    finally:
        app.dependency_overrides.clear()

    # Rejected paced attempt rolled back the hourly counter cleanly.
    assert store.used(subject="ip:testclient", bucket="auth") == 2


def test_store_never_keeps_plaintext_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = _service(tmp_path, monkeypatch)
    pair = service.signup("a@example.com", "password123")

    user = service.store.get_user_by_email("a@example.com")
    assert user is not None
    assert user["password_hash"].startswith("scrypt$")
    assert "password123" not in user["password_hash"]

    row = service.store.get_refresh_token_by_hash(hash_refresh_token(pair.refresh_token))
    assert row is not None
    assert row["token_hash"] != pair.refresh_token


def test_api_signup_login_me_and_disabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = _service(tmp_path, monkeypatch)
    app.dependency_overrides[get_auth_service] = lambda: service
    try:
        with TestClient(app) as client:
            signup = client.post(
                "/auth/signup",
                json={"email": "x@y.com", "password": "password123"},
            )
            assert signup.status_code == 201
            tokens = signup.json()
            me = client.get(
                "/auth/me",
                headers={"Authorization": f"Bearer {tokens['access_token']}"},
            )
            assert me.status_code == 200
            assert me.json()["email"] == "x@y.com"

            login = client.post(
                "/auth/login",
                json={"email": "x@y.com", "password": "password123"},
            )
            assert login.status_code == 200
    finally:
        app.dependency_overrides.clear()

    monkeypatch.setattr(settings, "auth_enabled", False)
    with TestClient(app) as client:
        disabled = client.post(
            "/auth/signup",
            json={"email": "z@y.com", "password": "password123"},
        )
        assert disabled.status_code == 404
