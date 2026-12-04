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
