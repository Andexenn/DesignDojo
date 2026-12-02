"""Timestamp-versioned MySQL / OCI MySQL HeatWave schema migration runner.

Migrations live under ``designdojo/migrations/mysql/`` and follow Flyway-style
UTC timestamp naming: ``V<YYYYMMDDHHMMSS>__<description>.sql``.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from designdojo.config import Settings, settings
from designdojo.core.db import (
    MySQLConfig,
    _build_mysql_ssl_kwargs,
    is_mysql_url,
    open_db_connection,
    parse_mysql_url,
)

MIGRATION_FILENAME_RE = re.compile(r"^V(?P<version>\d{14})__(?P<slug>[A-Za-z0-9_]+)\.sql$")
DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations" / "mysql"
_MYSQL_LOCK_NAME = "designdojo_schema_migrations"


class MigrationError(RuntimeError):
    """Base error raised for invalid or failed MySQL migrations."""


class MigrationChecksumError(MigrationError):
    """Raised when an already-applied migration file was modified on disk."""


@dataclass(frozen=True)
class MigrationFile:
    """Parsed timestamped SQL migration file metadata."""

    version: str
    description: str
    script_name: str
    path: Path
    checksum_sha256: str
    sql_text: str


def _normalize_sql(raw: str) -> str:
    return raw.replace("\r\n", "\n").replace("\r", "\n")


def compute_sha256(raw: str) -> str:
    """Computes a deterministic LF-normalized SHA-256 checksum for a migration script."""
    return hashlib.sha256(_normalize_sql(raw).encode("utf-8")).hexdigest()


def discover_migrations(migrations_dir: Path | None = None) -> list[MigrationFile]:
    """Discovers and sorts all ``VYYYYMMDDHHMMSS__*.sql`` migrations ascending by timestamp."""
    target_dir = migrations_dir or DEFAULT_MIGRATIONS_DIR
    if not target_dir.is_dir():
        return []

    items: list[MigrationFile] = []
    seen_versions: dict[str, str] = {}
    for path in sorted(target_dir.glob("*.sql")):
        match = MIGRATION_FILENAME_RE.match(path.name)
        if not match:
            raise MigrationError(
                f"Invalid migration filename '{path.name}'; expected VYYYYMMDDHHMMSS__slug.sql."
            )
        version = match.group("version")
        slug = match.group("slug").replace("_", " ")
        if version in seen_versions:
            raise MigrationError(
                f"Duplicate migration timestamp '{version}': "
                f"{seen_versions[version]} and {path.name}"
            )
        seen_versions[version] = path.name
        raw_sql = path.read_text(encoding="utf-8")
        items.append(
            MigrationFile(
                version=version,
                description=slug,
                script_name=path.name,
                path=path,
                checksum_sha256=compute_sha256(raw_sql),
                sql_text=_normalize_sql(raw_sql),
            )
        )

    return sorted(items, key=lambda item: item.version)


def split_sql_statements(sql_text: str) -> list[str]:
    """Splits a SQL migration file on top-level semicolons, ignoring comments and quotes."""
    statements: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(sql_text)
    in_single = False
    in_double = False
    in_backtick = False

    while i < n:
        ch = sql_text[i]
        nxt = sql_text[i + 1] if i + 1 < n else ""

        if not (in_single or in_double or in_backtick):
            if ch == "-" and nxt == "-":
                end = sql_text.find("\n", i)
                i = n if end == -1 else end + 1
                continue
            if ch == "#":
                end = sql_text.find("\n", i)
                i = n if end == -1 else end + 1
                continue
            if ch == "/" and nxt == "*":
                end = sql_text.find("*/", i + 2)
                if end == -1:
                    raise MigrationError("Unterminated /* ... */ SQL comment block.")
                i = end + 2
                continue

        if ch == "'" and not (in_double or in_backtick):
            if in_single and nxt == "'":
                buf.append("''")
                i += 2
                continue
            in_single = not in_single
        elif ch == '"' and not (in_single or in_backtick):
            if in_double and nxt == '"':
                buf.append('""')
                i += 2
                continue
            in_double = not in_double
        elif ch == "`" and not (in_single or in_double):
            in_backtick = not in_backtick
        elif ch == "\\" and (in_single or in_double) and i + 1 < n:
            buf.append(ch + nxt)
            i += 2
            continue
        elif ch == ";" and not (in_single or in_double or in_backtick):
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf.clear()
            i += 1
            continue

        buf.append(ch)
        i += 1

    trailing = "".join(buf).strip()
    if trailing:
        statements.append(trailing)
    return statements


def ensure_mysql_database_exists(mysql_cfg: MySQLConfig) -> None:
    """Runs CREATE DATABASE IF NOT EXISTS using server-level PyMySQL connection."""
    import pymysql

    if not re.fullmatch(r"[A-Za-z0-9_]+", mysql_cfg.database):
        raise MigrationError(f"Unsafe MySQL database identifier '{mysql_cfg.database}'.")

    raw_conn = pymysql.connect(
        host=mysql_cfg.host,
        port=mysql_cfg.port,
        user=mysql_cfg.user,
        password=mysql_cfg.password,
        charset="utf8mb4",
        connect_timeout=10,
        read_timeout=30,
        write_timeout=30,
        autocommit=True,
        **_build_mysql_ssl_kwargs(mysql_cfg),
    )
    try:
        with raw_conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{mysql_cfg.database}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
    finally:
        raw_conn.close()


def _ensure_schema_migrations_table(conn: Any) -> None:
    suffix = (
        " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"
        if conn.backend == "mysql"
        else ""
    )
    conn.execute_rowcount(
        f"""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version VARCHAR(32) NOT NULL,
            description VARCHAR(255) NOT NULL,
            script_name VARCHAR(255) NOT NULL,
            checksum_sha256 CHAR(64) NOT NULL,
            applied_at VARCHAR(64) NOT NULL,
            execution_ms INT NOT NULL,
            PRIMARY KEY (version)
        ){suffix}
        """
    )
    conn.commit()


def _load_applied_checksums(conn: Any) -> dict[str, tuple[str, str]]:
    rows = conn.fetchall(
        "SELECT version, checksum_sha256, applied_at FROM schema_migrations ORDER BY version ASC"
    )
    return {str(r[0]): (str(r[1]), str(r[2])) for r in rows}


def _acquire_mysql_lock(conn: Any) -> None:
    if conn.backend != "mysql":
        return
    row = conn.fetchone("SELECT GET_LOCK(?, 30)", (_MYSQL_LOCK_NAME,))
    if not row or int(row[0] or 0) != 1:
        raise MigrationError("Could not acquire MySQL advisory lock for schema migrations.")


def _release_mysql_lock(conn: Any) -> None:
    if conn.backend != "mysql":
        return
    try:
        conn.fetchone("SELECT RELEASE_LOCK(?)", (_MYSQL_LOCK_NAME,))
    except Exception:
        pass


def apply_mysql_migrations(
    mysql_cfg: MySQLConfig,
    *,
    migrations_dir: Path | None = None,
    create_db: bool = False,
    conn_override: Any | None = None,
) -> list[str]:
    """Applies all pending timestamped MySQL migrations safely under an advisory lock."""
    migrations = discover_migrations(migrations_dir)
    if create_db and conn_override is None:
        ensure_mysql_database_exists(mysql_cfg)

    def _run(conn: Any) -> list[str]:
        _acquire_mysql_lock(conn)
        try:
            _ensure_schema_migrations_table(conn)
            applied = _load_applied_checksums(conn)
            newly_applied: list[str] = []

            for mig in migrations:
                if mig.version in applied:
                    prev_sha, _ = applied[mig.version]
                    if prev_sha != mig.checksum_sha256:
                        raise MigrationChecksumError(
                            f"Checksum mismatch for already-applied migration '{mig.script_name}': "
                            f"expected {prev_sha}, found {mig.checksum_sha256}."
                        )
                    continue

                started = time.perf_counter()
                statements = split_sql_statements(mig.sql_text)
                for stmt in statements:
                    conn.execute_rowcount(stmt)
                elapsed_ms = max(0, int((time.perf_counter() - started) * 1000))

                conn.execute_rowcount(
                    """
                    INSERT INTO schema_migrations
                    (version, description, script_name, checksum_sha256, applied_at, execution_ms)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        mig.version,
                        mig.description,
                        mig.script_name,
                        mig.checksum_sha256,
                        datetime.now(UTC).isoformat(),
                        elapsed_ms,
                    ),
                )
                conn.commit()
                newly_applied.append(mig.version)

            return newly_applied
        finally:
            _release_mysql_lock(conn)

    if conn_override is not None:
        return _run(conn_override)

    with open_db_connection("mysql", mysql_cfg=mysql_cfg) as conn:
        return _run(conn)


def get_migration_status(
    mysql_cfg: MySQLConfig,
    *,
    migrations_dir: Path | None = None,
    conn_override: Any | None = None,
) -> list[dict[str, str]]:
    """Returns applied/pending status rows for all discovered timestamped migrations."""
    migrations = discover_migrations(migrations_dir)

    def _inspect(conn: Any) -> list[dict[str, str]]:
        _ensure_schema_migrations_table(conn)
        applied = _load_applied_checksums(conn)
        rows: list[dict[str, str]] = []
        for mig in migrations:
            if mig.version in applied:
                prev_sha, applied_at = applied[mig.version]
                state = "APPLIED" if prev_sha == mig.checksum_sha256 else "CHECKSUM_MISMATCH"
            else:
                applied_at = ""
                state = "PENDING"
            rows.append(
                {
                    "version": mig.version,
                    "script_name": mig.script_name,
                    "state": state,
                    "applied_at": applied_at,
                }
            )
        return rows

    if conn_override is not None:
        return _inspect(conn_override)

    with open_db_connection("mysql", mysql_cfg=mysql_cfg) as conn:
        return _inspect(conn)


def create_migration_template(slug: str, *, migrations_dir: Path | None = None) -> Path:
    """Scaffolds a new UTC timestamped ``V<YYYYMMDDHHMMSS>__<slug>.sql`` file."""
    clean_slug = re.sub(r"[^A-Za-z0-9_]+", "_", (slug or "").strip()).strip("_").lower()
    if not clean_slug:
        raise MigrationError("Migration description slug cannot be empty.")

    target_dir = migrations_dir or DEFAULT_MIGRATIONS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    while any(target_dir.glob(f"V{ts}__*.sql")):
        ts = str(int(ts) + 1)
    filename = f"V{ts}__{clean_slug}.sql"
    path = target_dir / filename
    path.write_text(
        f"-- Timestamp: {ts}\n-- Description: {clean_slug.replace('_', ' ')}\n\n",
        encoding="utf-8",
    )
    return path


def _resolve_target_mysql(
    database_url: str | None, cfg: Settings | None = None
) -> MySQLConfig | None:
    eff = cfg or settings
    raw_url = (database_url if database_url is not None else eff.database_url) or ""
    if not raw_url.strip():
        return None
    if not is_mysql_url(raw_url):
        raise MigrationError("Provided DATABASE_URL is not a mysql:// or mysql+pymysql:// URL.")
    if database_url is None and eff.deployment_mode != "cloud":
        return None
    return parse_mysql_url(raw_url)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DesignDojo MySQL HeatWave migrations CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd in ("apply", "status"):
        p = sub.add_parser(cmd)
        p.add_argument("--database-url", default=None, help="Explicit MySQL DATABASE_URL override")
        p.add_argument("--dir", type=Path, default=None, help="Custom migrations directory")
        if cmd == "apply":
            p.add_argument(
                "--create-db",
                action="store_true",
                help="Run CREATE DATABASE IF NOT EXISTS before applying migrations",
            )

    p_new = sub.add_parser("new", help="Create a new timestamped migration template")
    p_new.add_argument("slug", help="Short snake_case description (e.g. add_session_tags)")
    p_new.add_argument("--dir", type=Path, default=None, help="Custom migrations directory")

    args = parser.parse_args(argv)
    if args.command == "new":
        created = create_migration_template(args.slug, migrations_dir=args.dir)
        print(f"Created {created}")
        return 0

    mysql_cfg = _resolve_target_mysql(args.database_url)
    if mysql_cfg is None:
        print(
            "Persistence backend is sqlite (or DATABASE_URL unset in local mode); "
            "skipping MySQL migrations."
        )
        return 0

    if args.command == "status":
        rows = get_migration_status(mysql_cfg, migrations_dir=args.dir)
        for row in rows:
            print(f"{row['version']}  {row['state']:<18} {row['script_name']}  {row['applied_at']}")
        return 0

    applied = apply_mysql_migrations(
        mysql_cfg,
        migrations_dir=args.dir,
        create_db=args.create_db,
    )
    if applied:
        print(
            f"Applied {len(applied)} MySQL migration(s) to {mysql_cfg.safe_dsn}: "
            f"{', '.join(applied)}"
        )
    else:
        print(f"MySQL schema at {mysql_cfg.safe_dsn} is already up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
