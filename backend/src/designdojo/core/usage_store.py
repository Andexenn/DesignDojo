"""Durable Free Tier usage counters (issue #20).

The old limiter kept a ``deque`` per IP in process memory, so every container
restart handed visitors a fresh allowance. Counters now live next to the rest of
the session state: SQLite for local/packaged installs, OCI MySQL HeatWave in
cloud mode.

One row per subject and period holds all three dimensions (turns, sessions,
tokens). Increments are a single atomic upsert inside a write transaction, so two
concurrent turns cannot lose counts, and the period rolls over automatically
when the hour bucket changes.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from designdojo.config import settings
from designdojo.core.db import (
    DatabaseBackend,
    DBConnection,
    MySQLConfig,
    open_db_connection,
    resolve_persistence_backend,
)
from fastapi import HTTPException

UsageBucket = Literal["turns", "sessions", "tokens", "auth"]

_UPSERT_SQLITE = """
INSERT INTO usage_quotas (
    subject_key, period_type, period_start,
    turns_used, sessions_used, tokens_used, updated_at
) VALUES (?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(subject_key, period_type, period_start) DO UPDATE SET
    turns_used = turns_used + excluded.turns_used,
    sessions_used = sessions_used + excluded.sessions_used,
    tokens_used = tokens_used + excluded.tokens_used,
    updated_at = excluded.updated_at
"""
_UPSERT_MYSQL = """
INSERT INTO usage_quotas (
    subject_key, period_type, period_start,
    turns_used, sessions_used, tokens_used, updated_at
) VALUES (?, ?, ?, ?, ?, ?, ?)
ON DUPLICATE KEY UPDATE
    turns_used = turns_used + VALUES(turns_used),
    sessions_used = sessions_used + VALUES(sessions_used),
    tokens_used = tokens_used + VALUES(tokens_used),
    updated_at = VALUES(updated_at)
"""
_SELECT_SQL = """
SELECT turns_used, sessions_used, tokens_used
FROM usage_quotas
WHERE subject_key = ? AND period_type = ? AND period_start = ?
"""
_CREATE_SQLITE = """
CREATE TABLE IF NOT EXISTS usage_quotas (
    subject_key TEXT NOT NULL,
    period_type TEXT NOT NULL,
    period_start INTEGER NOT NULL,
    turns_used INTEGER NOT NULL DEFAULT 0,
    sessions_used INTEGER NOT NULL DEFAULT 0,
    tokens_used INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (subject_key, period_type, period_start)
)
"""

_PERIOD_TYPE = "hour"
_AUTH_PERIOD_TYPE = "auth_hour"
_READY_LOCK = threading.Lock()


def _period_type(bucket: UsageBucket) -> str:
    """Period key for a bucket.

    Auth attempts share the ``usage_quotas`` table but live under their own
    period key, so they never contaminate the Free Tier interview counters
    stored under ``"hour"``.
    """
    return _AUTH_PERIOD_TYPE if bucket == "auth" else _PERIOD_TYPE


@dataclass(frozen=True)
class UsageSnapshot:
    """Immutable view of one subject's counters in the current period."""

    subject_key: str
    period_start: int
    reset_at: int
    turns_used: int
    sessions_used: int
    tokens_used: int

    def used(self, bucket: UsageBucket) -> int:
        return {
            "turns": self.turns_used,
            "sessions": self.sessions_used,
            "tokens": self.tokens_used,
        }[bucket]


@dataclass(frozen=True)
class UsageDecision:
    """Outcome of one quota check, carrying the standard rate-limit headers."""

    bucket: UsageBucket
    limit: int
    used: int
    remaining: int
    reset_at: int
    retry_after: int

    def headers(self) -> dict[str, str]:
        return {
            "X-RateLimit-Limit": str(self.limit),
            "X-RateLimit-Remaining": str(self.remaining),
            "X-RateLimit-Reset": str(self.reset_at),
        }


class QuotaExceeded(HTTPException):
    """HTTP 429 with headers plus a machine-readable body for the exhausted dimension."""

    def __init__(
        self,
        *,
        bucket: UsageBucket,
        limit: int,
        subject: str,
        reset_at: int,
        retry_after: int,
    ) -> None:
        scope = "per account" if subject.startswith("user:") else "per IP"
        if bucket == "auth":
            detail = (
                f"Too many authentication attempts ({limit}/hour {scope}). "
                "Please wait before trying again."
            )
        else:
            detail = (
                f"Free tier rate limit reached ({limit} {bucket}/hour {scope}). "
                "Open Settings -> Bring Your Own Key (or Connect with OpenRouter) "
                "for unlimited turns with zero server key storage."
            )
        super().__init__(
            status_code=429,
            detail=detail,
            headers={
                "Retry-After": str(retry_after),
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(reset_at),
            },
        )
        if bucket == "auth":
            self.payload: dict[str, object] = {
                "code": "RATE_LIMITED",
                "dimension": "auth",
                "limit": limit,
                "reset_at": reset_at,
                "retry_after": retry_after,
            }
            return
        self.payload = {
            "code": "QUOTA_EXCEEDED",
            "dimension": bucket,
            "limit": limit,
            "reset_at": reset_at,
            "retry_after": retry_after,
            "upgrade_options": ["byok", "pro"],
        }


class UsageStore:
    """Durable, atomic per-subject counter store over SQLite or MySQL.

    With no explicit target the store follows ``settings`` on every call, which is
    what the process-wide limiter uses. Tests pass ``db_path`` to isolate
    themselves and to simulate a restart by constructing a second store on the
    same file.
    """

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        database_url: str | None = None,
        window_seconds: int = 3600,
    ) -> None:
        self.window_seconds = max(1, int(window_seconds))
        self._explicit = db_path is not None or database_url is not None
        self._fixed_db_path = Path(db_path) if db_path is not None else None
        self._fixed_database_url = database_url
        self._ready_key: tuple[str, str] | None = None
        self._backend: DatabaseBackend = "sqlite"
        self._sqlite_path: Path | None = None
        self._mysql_config: MySQLConfig | None = None

    # ------------------------------------------------------------------
    # Target resolution and schema bootstrap
    # ------------------------------------------------------------------
    def _resolve_target(self) -> tuple[DatabaseBackend, Path | None, MySQLConfig | None]:
        if self._explicit:
            backend, mysql_cfg = resolve_persistence_backend(
                db_path=self._fixed_db_path,
                database_url=self._fixed_database_url,
            )
            sqlite_path = (
                self._fixed_db_path if self._fixed_db_path is not None else None
            )
            if backend == "sqlite" and sqlite_path is None:
                sqlite_path = Path(settings.checkpoint_db_path)
        else:
            backend, mysql_cfg = resolve_persistence_backend()
            sqlite_path = (
                Path(settings.checkpoint_db_path) if backend == "sqlite" else None
            )
        return backend, sqlite_path, mysql_cfg

    def _ensure_ready(self) -> None:
        backend, sqlite_path, mysql_cfg = self._resolve_target()
        key = (
            backend,
            str(sqlite_path)
            if sqlite_path is not None
            else (mysql_cfg.safe_dsn if mysql_cfg else ""),
        )
        with _READY_LOCK:
            if key == self._ready_key:
                return
            self._backend = backend
            self._sqlite_path = sqlite_path
            self._mysql_config = mysql_cfg
            if backend == "sqlite":
                assert sqlite_path is not None
                sqlite_path.parent.mkdir(parents=True, exist_ok=True)
                with open_db_connection("sqlite", db_path=sqlite_path) as conn:
                    conn.execute(_CREATE_SQLITE)
                    conn.commit()
            self._ready_key = key

    @contextmanager
    def _connect(self) -> Iterator[DBConnection]:
        self._ensure_ready()
        with open_db_connection(
            self._backend,
            db_path=self._sqlite_path,
            mysql_cfg=self._mysql_config,
        ) as conn:
            yield conn

    # ------------------------------------------------------------------
    # Period helpers
    # ------------------------------------------------------------------
    def period_start(self, now: float | None = None) -> int:
        """Hour-aligned epoch start for ``now`` (injectable so rollover is testable)."""
        timestamp = time.time() if now is None else float(now)
        return int(timestamp // self.window_seconds) * self.window_seconds

    def reset_at(self, now: float | None = None) -> int:
        return self.period_start(now) + self.window_seconds

    def _retry_after(self, now: float | None = None) -> int:
        timestamp = time.time() if now is None else float(now)
        return max(1, int(self.reset_at(now) - timestamp))

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------
    def _upsert_amount(
        self,
        conn: DBConnection,
        *,
        subject: str,
        period_start: int,
        bucket: UsageBucket,
        amount: int,
    ) -> None:
        amounts = {"turns": 0, "sessions": 0, "tokens": 0}
        col = "turns" if bucket == "auth" else bucket
        if col not in ("turns", "sessions", "tokens"):
            raise ValueError(f"Unknown usage bucket: {bucket!r}")
        amounts[col] = max(0, int(amount))
        sql = _UPSERT_MYSQL if self._backend == "mysql" else _UPSERT_SQLITE
        conn.execute(
            sql,
            (
                subject,
                _period_type(bucket),
                period_start,
                amounts["turns"],
                amounts["sessions"],
                amounts["tokens"],
                datetime.now(UTC).isoformat(),
            ),
        )

    def record(
        self,
        *,
        subject: str,
        bucket: UsageBucket,
        amount: int = 1,
        now: float | None = None,
    ) -> None:
        """Adds to a counter without enforcing a limit (used for token accounting)."""
        if amount <= 0:
            return
        period_start = self.period_start(now)
        with self._connect() as conn:
            conn.begin_transaction()
            self._upsert_amount(
                conn,
                subject=subject,
                period_start=period_start,
                bucket=bucket,
                amount=amount,
            )
            conn.commit()

    def check_and_record(
        self,
        *,
        subject: str,
        bucket: UsageBucket,
        limit_per_hour: int,
        amount: int = 1,
        now: float | None = None,
    ) -> UsageDecision:
        """Atomically records a hit and raises HTTP 429 when the budget is spent.

        The increment and the limit check share one write transaction, so a burst
        of concurrent requests cannot all observe the last free slot. A rejected
        request rolls back, leaving the counter at exactly the limit.
        """
        limit = max(1, int(limit_per_hour))
        period_start = self.period_start(now)
        with self._connect() as conn:
            conn.begin_transaction()
            self._upsert_amount(
                conn,
                subject=subject,
                period_start=period_start,
                bucket=bucket,
                amount=amount,
            )
            row = conn.fetchone(_SELECT_SQL, (subject, _period_type(bucket), period_start))
            used = self._used_from_row(row, bucket)
            if used > limit:
                self._raise_limit(
                    bucket=bucket,
                    limit=limit,
                    subject=subject,
                    now=now,
                )
            conn.commit()
        return UsageDecision(
            bucket=bucket,
            limit=limit,
            used=used,
            remaining=max(0, limit - used),
            reset_at=self.reset_at(now),
            retry_after=self._retry_after(now),
        )

    @staticmethod
    def _used_from_row(row: tuple[object, ...] | None, bucket: UsageBucket) -> int:
        if not row:
            return 0
        index = {"turns": 0, "sessions": 1, "tokens": 2, "auth": 0}[bucket]
        return int(row[index] or 0)

    def _raise_limit(
        self,
        *,
        bucket: UsageBucket,
        limit: int,
        subject: str,
        now: float | None = None,
    ) -> None:
        raise QuotaExceeded(
            bucket=bucket,
            limit=limit,
            subject=subject,
            reset_at=self.reset_at(now),
            retry_after=self._retry_after(now),
        )

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------
    def snapshot(self, *, subject: str, now: float | None = None) -> UsageSnapshot:
        period_start = self.period_start(now)
        with self._connect() as conn:
            row = conn.fetchone(_SELECT_SQL, (subject, _PERIOD_TYPE, period_start))
        return UsageSnapshot(
            subject_key=subject,
            period_start=period_start,
            reset_at=period_start + self.window_seconds,
            turns_used=self._used_from_row(row, "turns"),
            sessions_used=self._used_from_row(row, "sessions"),
            tokens_used=self._used_from_row(row, "tokens"),
        )

    def used(
        self,
        *,
        subject: str,
        bucket: UsageBucket,
        now: float | None = None,
    ) -> int:
        if bucket == "auth":
            period_start = self.period_start(now)
            with self._connect() as conn:
                row = conn.fetchone(
                    _SELECT_SQL, (subject, _period_type("auth"), period_start)
                )
            return self._used_from_row(row, "auth")
        return self.snapshot(subject=subject, now=now).used(bucket)

    def remaining(
        self,
        *,
        subject: str,
        bucket: UsageBucket,
        limit_per_hour: int,
        now: float | None = None,
    ) -> int:
        limit = max(1, int(limit_per_hour))
        return max(0, limit - self.used(subject=subject, bucket=bucket, now=now))

    def check_limit(
        self,
        *,
        subject: str,
        bucket: UsageBucket,
        limit_per_hour: int,
        now: float | None = None,
    ) -> None:
        """Raises HTTP 429 when a budget is already spent; records nothing.

        Used for the token ceiling, whose real cost is only known after a turn
        finishes and is added with :meth:`record`.
        """
        limit = max(1, int(limit_per_hour))
        used = self.used(subject=subject, bucket=bucket, now=now)
        if used >= limit:
            self._raise_limit(bucket=bucket, limit=limit, subject=subject, now=now)

    def reset(self) -> None:
        """Deletes every counter row (isolated tests and local development)."""
        with self._connect() as conn:
            conn.execute("DELETE FROM usage_quotas")
            conn.commit()
