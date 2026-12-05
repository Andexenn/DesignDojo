"""Issue #20: Free Tier counters survive restarts and are keyed per subject."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from designdojo.core.rate_limiter import usage_subject
from designdojo.core.session_access import SessionOwner
from designdojo.core.usage_store import UsageStore
from fastapi import HTTPException
from starlette.requests import Request


def _store(tmp_path: Path, *, window_seconds: int = 3600) -> UsageStore:
    return UsageStore(db_path=tmp_path / "usage.db", window_seconds=window_seconds)


def test_counters_survive_a_store_restart(tmp_path: Path) -> None:
    """A new store process reading the same file still sees an exhausted quota."""
    first = _store(tmp_path)
    first.check_and_record(subject="user:u-1", bucket="turns", limit_per_hour=2)
    first.check_and_record(subject="user:u-1", bucket="turns", limit_per_hour=2)

    restarted = _store(tmp_path)
    with pytest.raises(HTTPException) as rejected:
        restarted.check_and_record(subject="user:u-1", bucket="turns", limit_per_hour=2)

    assert rejected.value.status_code == 429
    assert "Retry-After" in rejected.value.headers
    assert restarted.snapshot(subject="user:u-1").turns_used == 2


def test_three_dimensions_are_tracked_independently(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.record(subject="guest:198.51.100.4", bucket="turns", amount=3)
    store.record(subject="guest:198.51.100.4", bucket="sessions", amount=1)
    store.record(subject="guest:198.51.100.4", bucket="tokens", amount=1234)

    snap = store.snapshot(subject="guest:198.51.100.4")
    assert (snap.turns_used, snap.sessions_used, snap.tokens_used) == (3, 1, 1234)
    assert store.remaining(
        subject="guest:198.51.100.4", bucket="turns", limit_per_hour=5
    ) == 2


def test_period_rollover_is_automatic_and_testable(tmp_path: Path) -> None:
    """Crossing the hour boundary resets the budget without waiting an hour."""
    store = _store(tmp_path, window_seconds=3600)
    now = 1_000_000.0

    store.check_and_record(subject="user:u-2", bucket="turns", limit_per_hour=1, now=now)
    with pytest.raises(HTTPException):
        store.check_and_record(subject="user:u-2", bucket="turns", limit_per_hour=1, now=now)

    # Same subject, next hour bucket: fresh allowance.
    store.check_and_record(
        subject="user:u-2",
        bucket="turns",
        limit_per_hour=1,
        now=now + 3600,
    )
    assert store.snapshot(subject="user:u-2", now=now).turns_used == 1
    assert store.snapshot(subject="user:u-2", now=now + 3600).turns_used == 1


def test_a_rejected_hit_rolls_back_so_the_counter_does_not_inflate(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.check_and_record(subject="user:u-3", bucket="turns", limit_per_hour=2)
    store.check_and_record(subject="user:u-3", bucket="turns", limit_per_hour=2)
    for _ in range(3):
        with pytest.raises(HTTPException):
            store.check_and_record(subject="user:u-3", bucket="turns", limit_per_hour=2)
    assert store.snapshot(subject="user:u-3").turns_used == 2


def test_concurrent_increments_do_not_lose_counts(tmp_path: Path) -> None:
    store = _store(tmp_path)
    workers = 16
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(
            pool.map(
                lambda _: store.record(subject="user:u-4", bucket="tokens", amount=5),
                range(workers),
            )
        )
    assert store.snapshot(subject="user:u-4").tokens_used == workers * 5


def test_subjects_have_independent_budgets(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.check_and_record(subject="user:a", bucket="turns", limit_per_hour=1)
    with pytest.raises(HTTPException):
        store.check_and_record(subject="user:a", bucket="turns", limit_per_hour=1)

    # Another user and an anonymous IP are untouched.
    store.check_and_record(subject="user:b", bucket="turns", limit_per_hour=1)
    store.check_and_record(subject="guest:203.0.113.8", bucket="turns", limit_per_hour=1)


def test_token_limit_is_checked_without_consuming(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.record(subject="user:u-5", bucket="tokens", amount=900)
    store.check_limit(subject="user:u-5", bucket="tokens", limit_per_hour=1000)

    store.record(subject="user:u-5", bucket="tokens", amount=100)
    with pytest.raises(HTTPException) as rejected:
        store.check_limit(subject="user:u-5", bucket="tokens", limit_per_hour=1000)
    assert rejected.value.status_code == 429
    # Checking never adds usage: still exactly at the ceiling.
    assert store.snapshot(subject="user:u-5").tokens_used == 1000


def _request(ip: str) -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [(b"x-forwarded-for", ip.encode())],
            "client": ("127.0.0.1", 1234),
        }
    )


def test_authenticated_users_are_keyed_by_user_and_guests_by_ip() -> None:
    user = SessionOwner(kind="user", id="user-42")
    guest = SessionOwner(kind="guest", id="guest-token-a")

    assert usage_subject(user, _request("203.0.113.1")) == "user:user-42"
    # A different IP does not hand the signed-in user a new budget.
    assert usage_subject(user, _request("203.0.113.2")) == "user:user-42"

    assert usage_subject(guest, _request("203.0.113.1")) == "guest:203.0.113.1"
    # Rotating the guest token keeps the same IP budget.
    other_guest = SessionOwner(kind="guest", id="guest-token-b")
    assert usage_subject(other_guest, _request("203.0.113.1")) == "guest:203.0.113.1"
    assert usage_subject(None, _request("203.0.113.1")) == "guest:203.0.113.1"
