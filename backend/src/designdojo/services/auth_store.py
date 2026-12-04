"""Durable auth storage for users, OAuth links and rotating refresh tokens.

SQLite (local) creates its schema on first use; MySQL (cloud) gets the same tables
from the versioned migration added with #13.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from designdojo.config import settings
from designdojo.core.db import open_db_connection, resolve_persistence_backend

_USER_COLUMNS = (
    "user_id",
    "email",
    "password_hash",
    "display_name",
    "email_verified_at",
    "created_at",
    "updated_at",
    "last_login_at",
    "disabled_at",
)
_REFRESH_COLUMNS = (
    "token_id",
    "user_id",
    "token_hash",
    "family_id",
    "expires_at",
    "created_at",
    "revoked_at",
    "replaced_by",
)


def utcnow() -> str:
    return datetime.now(UTC).isoformat()


class AuthStore:
    """Thread-safe-enough per-operation storage over SQLite or MySQL."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        database_url: str | None = None,
    ) -> None:
        self.backend, self._mysql_config = resolve_persistence_backend(
            db_path=db_path,
            database_url=database_url,
        )
        self.db_path: Path | None = (
            Path(db_path or settings.checkpoint_db_path) if self.backend == "sqlite" else None
        )
        self._init_db()

    def _connect(self):
        return open_db_connection(
            self.backend,
            db_path=self.db_path,
            mysql_cfg=self._mysql_config,
            sqlite_timeout=15.0,
        )

    def _init_db(self) -> None:
        if self.backend != "sqlite":
            return
        assert self.db_path is not None
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT,
                    display_name TEXT NOT NULL DEFAULT '',
                    email_verified_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_login_at TEXT,
                    disabled_at TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS oauth_accounts (
                    oauth_account_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    provider_account_id TEXT NOT NULL,
                    provider_email TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE (provider, provider_account_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS refresh_tokens (
                    token_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    family_id TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT,
                    replaced_by TEXT,
                    user_agent TEXT NOT NULL DEFAULT '',
                    ip_address TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_refresh_user ON refresh_tokens(user_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_refresh_family ON refresh_tokens(family_id)"
            )
            conn.commit()

    @staticmethod
    def _row_to_user(row: tuple[Any, ...] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return dict(zip(_USER_COLUMNS, row, strict=False))

    @staticmethod
    def _row_to_refresh(row: tuple[Any, ...] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return dict(zip(_REFRESH_COLUMNS, row, strict=False))

    def create_user(
        self,
        *,
        user_id: str,
        email: str,
        password_hash: str,
        display_name: str,
        created_at: str,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (
                    user_id, email, password_hash, display_name,
                    email_verified_at, created_at, updated_at,
                    last_login_at, disabled_at
                ) VALUES (?, ?, ?, ?, NULL, ?, ?, NULL, NULL)
                """,
                (user_id, email, password_hash, display_name, created_at, created_at),
            )
            conn.commit()
        return {
            "user_id": user_id,
            "email": email,
            "password_hash": password_hash,
            "display_name": display_name,
            "email_verified_at": None,
            "created_at": created_at,
            "updated_at": created_at,
            "last_login_at": None,
            "disabled_at": None,
        }

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.fetchone(
                f"SELECT {', '.join(_USER_COLUMNS)} FROM users WHERE email = ?",
                (email,),
            )
        return self._row_to_user(row)

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.fetchone(
                f"SELECT {', '.join(_USER_COLUMNS)} FROM users WHERE user_id = ?",
                (user_id,),
            )
        return self._row_to_user(row)

    def touch_last_login(self, user_id: str, timestamp: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET last_login_at = ?, updated_at = ? WHERE user_id = ?",
                (timestamp, timestamp, user_id),
            )
            conn.commit()

    def insert_refresh_token(
        self,
        *,
        token_id: str,
        user_id: str,
        token_hash: str,
        family_id: str,
        expires_at: str,
        created_at: str,
        user_agent: str = "",
        ip_address: str = "",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO refresh_tokens (
                    token_id, user_id, token_hash, family_id,
                    expires_at, created_at, revoked_at, replaced_by,
                    user_agent, ip_address
                ) VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?)
                """,
                (
                    token_id,
                    user_id,
                    token_hash,
                    family_id,
                    expires_at,
                    created_at,
                    user_agent[:255],
                    ip_address[:64],
                ),
            )
            conn.commit()

    def get_refresh_token_by_hash(self, token_hash: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.fetchone(
                f"SELECT {', '.join(_REFRESH_COLUMNS)} "
                "FROM refresh_tokens WHERE token_hash = ?",
                (token_hash,),
            )
        return self._row_to_refresh(row)

    def revoke_refresh_token(
        self,
        token_id: str,
        *,
        replaced_by: str | None = None,
        revoked_at: str | None = None,
    ) -> int:
        timestamp = revoked_at or utcnow()
        with self._connect() as conn:
            updated = conn.execute_rowcount(
                """
                UPDATE refresh_tokens
                SET revoked_at = ?, replaced_by = COALESCE(?, replaced_by)
                WHERE token_id = ? AND revoked_at IS NULL
                """,
                (timestamp, replaced_by, token_id),
            )
            conn.commit()
        return updated

    def revoke_refresh_family(self, family_id: str, *, revoked_at: str | None = None) -> int:
        timestamp = revoked_at or utcnow()
        with self._connect() as conn:
            updated = conn.execute_rowcount(
                """
                UPDATE refresh_tokens SET revoked_at = ?
                WHERE family_id = ? AND revoked_at IS NULL
                """,
                (timestamp, family_id),
            )
            conn.commit()
        return updated
