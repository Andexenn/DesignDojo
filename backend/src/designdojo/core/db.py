"""Shared dual-backend (SQLite local / MySQL HeatWave cloud) persistence helpers."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs, unquote, urlsplit

from designdojo.config import Settings, settings

DatabaseBackend = Literal["sqlite", "mysql"]
_MYSQL_SCHEMES = ("mysql", "mysql+pymysql")


@dataclass(frozen=True)
class MySQLConfig:
    """Parsed MySQL connection parameters with credential-free display helper."""

    host: str
    port: int
    user: str
    password: str
    database: str
    ssl_mode: str = ""
    ssl_ca: str = ""

    @property
    def safe_dsn(self) -> str:
        """Returns a sanitized connection identifier without username or password."""
        return f"mysql://{self.host}:{self.port}/{self.database}"


def is_mysql_url(url: str | None) -> bool:
    """Returns True when `url` uses a supported MySQL scheme."""
    raw = (url or "").strip().lower()
    return raw.startswith(("mysql://", "mysql+pymysql://"))


def parse_mysql_url(raw_url: str) -> MySQLConfig:
    """Parses a `mysql://` or `mysql+pymysql://` URL into `MySQLConfig`."""
    parsed = urlsplit((raw_url or "").strip())
    scheme = parsed.scheme.lower()
    if scheme not in _MYSQL_SCHEMES:
        raise ValueError(f"Unsupported MySQL URL scheme '{parsed.scheme}'.")

    host = (parsed.hostname or "").strip()
    if not host:
        raise ValueError("DATABASE_URL is missing a MySQL host.")

    database = unquote((parsed.path or "").lstrip("/")).strip()
    if not database:
        raise ValueError("DATABASE_URL is missing a MySQL database name.")

    port = parsed.port or 3306
    user = unquote(parsed.username or "")
    password = unquote(parsed.password or "")

    query = parse_qs(parsed.query, keep_blank_values=False)
    ssl_mode = (query.get("ssl_mode") or query.get("ssl-mode") or [""])[0].strip().upper()
    ssl_ca = (query.get("ssl_ca") or query.get("ssl-ca") or [""])[0].strip()

    return MySQLConfig(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        ssl_mode=ssl_mode,
        ssl_ca=ssl_ca,
    )


def resolve_persistence_backend(
    *,
    cfg: Settings | None = None,
    db_path: str | Path | None = None,
    database_url: str | None = None,
) -> tuple[DatabaseBackend, MySQLConfig | None]:
    """Selects SQLite (local/explicit path) vs MySQL (cloud with MySQL DATABASE_URL)."""
    if db_path is not None:
        return "sqlite", None

    if database_url is not None:
        if is_mysql_url(database_url):
            return "mysql", parse_mysql_url(database_url)
        return "sqlite", None

    eff_cfg = cfg or settings
    if eff_cfg.resolved_database_backend == "mysql":
        return "mysql", parse_mysql_url(eff_cfg.database_url)
    return "sqlite", None


def _build_mysql_ssl_kwargs(mysql_cfg: MySQLConfig) -> dict[str, Any]:
    if mysql_cfg.ssl_mode == "DISABLED":
        return {}
    if mysql_cfg.ssl_ca:
        return {"ssl": {"ca": mysql_cfg.ssl_ca}}
    if mysql_cfg.ssl_mode in ("REQUIRED", "PREFERRED"):
        return {"ssl": {"check_hostname": False}}
    return {}


class DBConnection:
    """Thin uniform wrapper over `sqlite3.Connection` and `pymysql.Connection`."""

    def __init__(self, raw_conn: Any, backend: DatabaseBackend) -> None:
        self._conn = raw_conn
        self.backend = backend

    def _prepare_sql(self, sql: str) -> str:
        if self.backend == "mysql":
            return sql.replace("?", "%s")
        return sql

    def execute(self, sql: str, params: Sequence[Any] = ()) -> Any:
        prepared = self._prepare_sql(sql)
        cursor = self._conn.cursor()
        cursor.execute(prepared, tuple(params))
        return cursor

    def execute_rowcount(self, sql: str, params: Sequence[Any] = ()) -> int:
        cursor = self.execute(sql, params)
        try:
            return int(cursor.rowcount or 0)
        finally:
            cursor.close()

    def fetchone(self, sql: str, params: Sequence[Any] = ()) -> tuple[Any, ...] | None:
        cursor = self.execute(sql, params)
        try:
            return cursor.fetchone()
        finally:
            cursor.close()

    def fetchall(self, sql: str, params: Sequence[Any] = ()) -> list[tuple[Any, ...]]:
        cursor = self.execute(sql, params)
        try:
            return list(cursor.fetchall())
        finally:
            cursor.close()

    def fetchall_dicts(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        cursor = self.execute(sql, params)
        try:
            columns = [col[0] for col in (cursor.description or ())]
            return [dict(zip(columns, row, strict=False)) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def begin_transaction(self) -> None:
        if self.backend == "sqlite":
            self._conn.execute("BEGIN IMMEDIATE")
        else:
            self._conn.begin()

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


@contextmanager
def open_db_connection(
    backend: DatabaseBackend,
    *,
    db_path: Path | None = None,
    mysql_cfg: MySQLConfig | None = None,
    sqlite_timeout: float = 15.0,
) -> Iterator[DBConnection]:
    """Opens a managed SQLite or MySQL connection that rolls back on error and always closes."""
    if backend == "mysql":
        if mysql_cfg is None:
            raise ValueError("MySQLConfig is required when backend='mysql'.")
        import pymysql

        raw_conn = pymysql.connect(
            host=mysql_cfg.host,
            port=mysql_cfg.port,
            user=mysql_cfg.user,
            password=mysql_cfg.password,
            database=mysql_cfg.database,
            charset="utf8mb4",
            connect_timeout=10,
            read_timeout=30,
            write_timeout=30,
            autocommit=False,
            **_build_mysql_ssl_kwargs(mysql_cfg),
        )
    else:
        if db_path is None:
            raise ValueError("db_path is required when backend='sqlite'.")
        raw_conn = sqlite3.connect(db_path, timeout=sqlite_timeout)
        raw_conn.execute(f"PRAGMA busy_timeout = {int(sqlite_timeout * 1000)}")

    conn = DBConnection(raw_conn, backend)
    try:
        yield conn
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass
