from __future__ import annotations

from pathlib import Path

import pytest
from designdojo.core.db import MySQLConfig, open_db_connection
from designdojo.core.migrations import (
    DEFAULT_MIGRATIONS_DIR,
    MigrationChecksumError,
    MigrationError,
    apply_mysql_migrations,
    create_migration_template,
    discover_migrations,
    get_migration_status,
    split_sql_statements,
)
from designdojo.core.migrations import (
    main as migrations_main,
)


def _fake_mysql_conn(sqlite_path: Path):
    """Adapts a temporary SQLite connection to exercise MySQL migration runner logic."""
    return open_db_connection("sqlite", db_path=sqlite_path)


def test_real_mysql_migrations_have_valid_timestamps_and_primary_keys() -> None:
    """Every packaged HeatWave migration file must parse cleanly and define PRIMARY KEYs."""
    migrations = discover_migrations(DEFAULT_MIGRATIONS_DIR)
    assert len(migrations) >= 2
    versions = [m.version for m in migrations]
    assert versions == sorted(versions)
    assert all(len(v) == 14 and v.isdigit() for v in versions)

    initial_stmts = split_sql_statements(migrations[0].sql_text)
    create_tables = [s for s in initial_stmts if s.upper().startswith("CREATE TABLE")]
    assert len(create_tables) == 4
    for ddl in create_tables:
        assert "PRIMARY KEY" in ddl.upper()


def test_split_sql_statements_ignores_comments_and_quoted_semicolons() -> None:
    sql = """
    -- comment with ; semicolon
    # hash comment ;
    /* block comment ;
       still inside */
    CREATE TABLE foo (id VARCHAR(64) PRIMARY KEY, note TEXT);
    INSERT INTO foo VALUES ('a;b', 'line;2');
    """
    stmts = split_sql_statements(sql)
    assert len(stmts) == 2
    assert stmts[0].startswith("CREATE TABLE foo")
    assert "'a;b'" in stmts[1]


def test_apply_migrations_idempotency_status_and_checksum_guard(tmp_path: Path) -> None:
    mig_dir = tmp_path / "migrations"
    mig_dir.mkdir()
    (mig_dir / "V20261202090000__create_items.sql").write_text(
        "CREATE TABLE items (id TEXT PRIMARY KEY, name TEXT NOT NULL);\n",
        encoding="utf-8",
    )
    (mig_dir / "V20261202090100__add_items_idx.sql").write_text(
        "CREATE INDEX idx_items_name ON items (name);\n",
        encoding="utf-8",
    )

    cfg = MySQLConfig(host="127.0.0.1", port=3306, user="u", password="p", database="designdojo")
    db_file = tmp_path / "test.db"

    with _fake_mysql_conn(db_file) as conn:
        pending = get_migration_status(cfg, migrations_dir=mig_dir, conn_override=conn)
        assert [row["state"] for row in pending] == ["PENDING", "PENDING"]

        applied = apply_mysql_migrations(cfg, migrations_dir=mig_dir, conn_override=conn)
        assert applied == ["20261202090000", "20261202090100"]

        # Re-running is an idempotent no-op
        applied_again = apply_mysql_migrations(cfg, migrations_dir=mig_dir, conn_override=conn)
        assert applied_again == []

        done = get_migration_status(cfg, migrations_dir=mig_dir, conn_override=conn)
        assert [row["state"] for row in done] == ["APPLIED", "APPLIED"]

    # Tampering with an already-applied migration raises MigrationChecksumError
    (mig_dir / "V20261202090000__create_items.sql").write_text(
        "CREATE TABLE items (id TEXT PRIMARY KEY, name TEXT);\n",
        encoding="utf-8",
    )
    with _fake_mysql_conn(db_file) as conn, pytest.raises(MigrationChecksumError):
        apply_mysql_migrations(cfg, migrations_dir=mig_dir, conn_override=conn)


def test_usage_quota_migration_defines_durable_counters() -> None:
    """Issue #20: one row per subject/period with all three dimensions."""
    usage = next(
        m
        for m in discover_migrations(DEFAULT_MIGRATIONS_DIR)
        if m.script_name.endswith("__add_usage_quotas.sql")
    )
    sql = usage.sql_text

    assert "CREATE TABLE IF NOT EXISTS usage_quotas" in sql
    assert "PRIMARY KEY (subject_key, period_type, period_start)" in sql
    for column in ("turns_used", "sessions_used", "tokens_used", "updated_at"):
        assert column in sql
    assert "ENGINE=InnoDB" in sql


def test_identity_migration_defines_users_oauth_and_hashed_refresh_tokens() -> None:
    """Issue #13: identity tables plus nullable, indexed owner columns."""
    identity = next(
        m
        for m in discover_migrations(DEFAULT_MIGRATIONS_DIR)
        if m.script_name.endswith("__add_identity_tables.sql")
    )
    sql = identity.sql_text
    create_sql = " ".join(
        stmt for stmt in split_sql_statements(sql) if stmt.upper().startswith("CREATE TABLE")
    )

    for table in ("users", "oauth_accounts", "refresh_tokens"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in create_sql
    assert create_sql.count("PRIMARY KEY") == 3
    assert "UNIQUE KEY uq_users_email (email)" in create_sql
    assert "UNIQUE KEY uq_oauth_provider_account" in create_sql

    # Refresh tokens are stored as a hash, never as a plaintext token.
    assert "token_hash CHAR(64) NOT NULL" in create_sql
    assert "UNIQUE KEY uq_refresh_token_hash" in create_sql
    assert "refresh_token VARCHAR" not in create_sql

    # Expand half: nullable owners survive existing rows, indexed for "my sessions".
    for table in ("interview_active_sessions", "interview_checkpoints", "traces"):
        assert f"ALTER TABLE {table} ADD COLUMN owner_user_id CHAR(36) NULL" in sql
    assert "idx_sessions_owner_updated" in sql
    assert "idx_traces_owner_created" in sql


def test_session_guest_and_share_migration_is_nullable_and_hash_only() -> None:
    """Issue #16: guest ownership plus hashed, expiring read-only share links."""
    migration = next(
        m
        for m in discover_migrations(DEFAULT_MIGRATIONS_DIR)
        if m.script_name.endswith("__add_session_guest_and_share.sql")
    )
    sql = migration.sql_text

    for column in (
        "guest_id CHAR(36) NULL",
        "share_token_hash CHAR(64) NULL",
        "share_expires_at VARCHAR(64) NULL",
    ):
        assert column in sql
    assert "idx_sessions_guest" in sql
    assert "UNIQUE INDEX uq_sessions_share_token" in sql
    assert "information_schema.COLUMNS" in sql
    # Only the hash is stored; a plaintext share token column would be a regression.
    assert "share_token VARCHAR" not in sql


def test_create_migration_template_and_sqlite_cli_noop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    created = create_migration_template("Add Session Tags", migrations_dir=tmp_path)
    assert created.name.endswith("__add_session_tags.sql")
    assert created.name.startswith("V20")
    assert len(created.name.split("__", 1)[0]) == 15

    with pytest.raises(MigrationError):
        discover_migrations_path = tmp_path / "bad"
        discover_migrations_path.mkdir()
        (discover_migrations_path / "bad_name.sql").write_text("SELECT 1;", encoding="utf-8")
        discover_migrations(discover_migrations_path)

    monkeypatch.setenv("DATABASE_URL", "")
    rc = migrations_main(["apply"])
    assert rc == 0
    assert "skipping MySQL migrations" in capsys.readouterr().out


def test_rate_limit_pacers_migration_defines_gcra_table() -> None:
    """GCRA leaky-bucket pacing state table defines PRIMARY KEY and InnoDB engine."""
    migration = next(
        m
        for m in discover_migrations(DEFAULT_MIGRATIONS_DIR)
        if m.script_name.endswith("__add_rate_limit_pacers.sql")
    )
    sql = migration.sql_text

    assert "CREATE TABLE IF NOT EXISTS rate_limit_pacers" in sql
    assert "PRIMARY KEY (subject_key, bucket)" in sql
    assert "tat_ms" in sql
    assert "updated_at" in sql
    assert "ENGINE=InnoDB" in sql
