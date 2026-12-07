"""Issue #20: Free Tier counters survive restarts and are keyed per subject."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from designdojo.core.rate_limiter import usage_subject
from designdojo.core.session_access import SessionOwner
from designdojo.core.usage_store import PacerConfig, QuotaExceeded, UsageStore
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


def test_gcra_pacer_enforces_burst_and_steady_interval(tmp_path: Path) -> None:
    """B=3, T=15s allows an initial burst of 3 then enforces 1 request per 15 seconds."""
    store = _store(tmp_path)

    for t in (0.0, 1.0, 2.0):
        decision = store.check_and_pace(
            subject="user:pacer-1",
            bucket="turns",
            burst=3,
            interval_seconds=15.0,
            now=t,
        )
        assert decision is not None

    with pytest.raises(QuotaExceeded) as exc_info:
        store.check_and_pace(
            subject="user:pacer-1",
            bucket="turns",
            burst=3,
            interval_seconds=15.0,
            now=3.0,
        )
    assert exc_info.value.status_code == 429
    assert exc_info.value.headers["Retry-After"] == "12"
    assert exc_info.value.payload["code"] == "RATE_LIMITED"
    assert exc_info.value.payload["dimension"] == "turns"

    store.check_and_pace(
        subject="user:pacer-1",
        bucket="turns",
        burst=3,
        interval_seconds=15.0,
        now=15.0,
    )
    with pytest.raises(QuotaExceeded) as exc_info2:
        store.check_and_pace(
            subject="user:pacer-1",
            bucket="turns",
            burst=3,
            interval_seconds=15.0,
            now=16.0,
        )
    assert exc_info2.value.headers["Retry-After"] == "14"

    store.check_and_pace(
        subject="user:pacer-1",
        bucket="turns",
        burst=3,
        interval_seconds=15.0,
        now=30.0,
    )

    # After waiting long enough for the bucket to drain completely, full burst=3 returns.
    for offset in (0.0, 0.2, 0.4):
        store.check_and_pace(
            subject="user:pacer-1",
            bucket="turns",
            burst=3,
            interval_seconds=15.0,
            now=120.0 + offset,
        )


def test_gcra_pacer_zero_burst_enforces_strict_spacing(tmp_path: Path) -> None:
    """B=1 leaves no burst slack: requests must be spaced by at least T seconds."""
    store = _store(tmp_path)
    store.check_and_pace(
        subject="ip:198.51.100.7",
        bucket="auth",
        burst=1,
        interval_seconds=10.0,
        now=0.0,
    )

    with pytest.raises(QuotaExceeded) as rejected:
        store.check_and_pace(
            subject="ip:198.51.100.7",
            bucket="auth",
            burst=1,
            interval_seconds=10.0,
            now=0.5,
        )
    assert rejected.value.headers["Retry-After"] == "10"
    assert rejected.value.payload["code"] == "RATE_LIMITED"
    assert rejected.value.payload["dimension"] == "auth"

    store.check_and_pace(
        subject="ip:198.51.100.7",
        bucket="auth",
        burst=1,
        interval_seconds=10.0,
        now=10.0,
    )


def test_gcra_pacer_survives_restart_and_hour_boundary(tmp_path: Path) -> None:
    """TAT persists across store restarts and does not reset on clock-hour boundaries."""
    first = _store(tmp_path, window_seconds=3600)
    first.check_and_pace(
        subject="user:persist",
        bucket="turns",
        burst=1,
        interval_seconds=20.0,
        now=3599.0,
    )

    restarted = _store(tmp_path, window_seconds=3600)
    with pytest.raises(QuotaExceeded) as rejected:
        restarted.check_and_pace(
            subject="user:persist",
            bucket="turns",
            burst=1,
            interval_seconds=20.0,
            now=3601.0,
        )
    assert rejected.value.headers["Retry-After"] == "18"


def test_gcra_pacer_rejection_rolls_back_hourly_quota_and_per_user_tat(tmp_path: Path) -> None:
    """A pacing 429 (per-user or global) must roll back earlier transaction writes."""
    store = _store(tmp_path)
    pacer = PacerConfig(burst=1, interval_seconds=30.0)

    # 1. Per-user pacing rejection rolls back turns_used.
    store.check_and_record(
        subject="user:tx-a",
        bucket="turns",
        limit_per_hour=10,
        now=100.0,
        pacer=pacer,
    )
    with pytest.raises(QuotaExceeded) as per_user_err:
        store.check_and_record(
            subject="user:tx-a",
            bucket="turns",
            limit_per_hour=10,
            now=105.0,
            pacer=pacer,
        )
    assert per_user_err.value.payload["dimension"] == "turns"
    assert store.snapshot(subject="user:tx-a", now=105.0).turns_used == 1

    # 2. Global pacing rejection rolls back BOTH User B's turns_used AND User B's TAT.
    global_pacer = PacerConfig(
        burst=1,
        interval_seconds=30.0,
        subject="global:llm",
        bucket="turns",
        global_scope=True,
    )
    store.check_and_record(
        subject="user:global-winner",
        bucket="turns",
        limit_per_hour=10,
        now=500.0,
        pacer=pacer,
        global_pacer=global_pacer,
    )
    with pytest.raises(QuotaExceeded) as global_err:
        store.check_and_record(
            subject="user:global-victim",
            bucket="turns",
            limit_per_hour=10,
            now=505.0,
            pacer=pacer,
            global_pacer=global_pacer,
        )
    assert global_err.value.payload["dimension"] == "global_llm"
    assert global_err.value.payload["scope"] == "global"
    assert store.snapshot(subject="user:global-victim", now=505.0).turns_used == 0

    # Because global rejection rolled back User B's pacer TAT, User B can proceed once
    # the global pacer interval expires (at t=530.0), without waiting for an unearned penalty.
    store.check_and_record(
        subject="user:global-victim",
        bucket="turns",
        limit_per_hour=10,
        now=530.0,
        pacer=pacer,
        global_pacer=global_pacer,
    )
    assert store.snapshot(subject="user:global-victim", now=530.0).turns_used == 1


def test_gcra_pacer_disabled_when_interval_zero(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for idx in range(5):
        res = store.check_and_pace(
            subject="user:nopace",
            bucket="turns",
            burst=1,
            interval_seconds=0.0,
            now=1000.0 + idx * 0.01,
        )
        assert res is None


def test_gcra_pacer_concurrent_requests_never_exceed_burst(tmp_path: Path) -> None:
    store = _store(tmp_path)
    workers = 12

    def _hit(_: int) -> bool:
        try:
            store.check_and_pace(
                subject="user:concurrent",
                bucket="turns",
                burst=3,
                interval_seconds=60.0,
                now=2000.0,
            )
            return True
        except QuotaExceeded:
            return False

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outcomes = list(pool.map(_hit, range(workers)))

    assert outcomes.count(True) == 3
    assert outcomes.count(False) == workers - 3
