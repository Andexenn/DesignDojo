from __future__ import annotations

import json
import re
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymysql
import pytest
from designdojo.config import Settings
from designdojo.core.db import parse_mysql_url, resolve_persistence_backend
from designdojo.graph.checkpointer import InterviewCheckpointer, SessionConcurrencyError
from designdojo.models.state import ChatMessage, InterviewState, ScorecardResult
from designdojo.observability.models import Trace
from designdojo.observability.store import LocalTraceStore


class _FakeMySQLCursor:
    """Translates our MySQL-dialect queries onto an in-memory SQLite DB for end-to-end testing."""

    def __init__(
        self,
        sqlite_conn: sqlite3.Connection,
        recorded_sql: list[tuple[str, tuple[Any, ...]]],
    ) -> None:
        self._conn = sqlite_conn
        self._recorded_sql = recorded_sql
        self._inner = sqlite_conn.cursor()
        self.description: Any = None
        self.rowcount: int = 0

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        self._recorded_sql.append((sql, params))
        translated = self._translate_to_sqlite(sql)
        if translated is None:
            self.description = None
            self.rowcount = 0
            return
        self._inner.execute(translated, params)
        self.description = self._inner.description
        self.rowcount = self._inner.rowcount

    def _translate_to_sqlite(self, sql: str) -> str | None:
        norm = " ".join(sql.split())
        sqlite_sql = norm.replace("%s", "?")

        if norm.upper().startswith("CREATE TABLE IF NOT EXISTS "):
            if "interview_checkpoints" in norm:
                return """
                    CREATE TABLE IF NOT EXISTS interview_checkpoints (
                        session_id TEXT NOT NULL,
                        turn_count INTEGER NOT NULL,
                        stage TEXT NOT NULL,
                        state_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        PRIMARY KEY (session_id, turn_count)
                    )
                """
            if "interview_active_sessions" in norm:
                return """
                    CREATE TABLE IF NOT EXISTS interview_active_sessions (
                        session_id TEXT PRIMARY KEY,
                        problem TEXT NOT NULL,
                        current_turn INTEGER NOT NULL,
                        current_stage TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        owner_user_id TEXT,
                        guest_id TEXT,
                        share_token_hash TEXT,
                        share_expires_at TEXT,
                        display_title TEXT,
                        pinned INTEGER NOT NULL DEFAULT 0
                    )
                """
            if "interview_idempotency" in norm:
                return """
                    CREATE TABLE IF NOT EXISTS interview_idempotency (
                        session_id TEXT NOT NULL,
                        client_turn_id TEXT NOT NULL,
                        turn_count INTEGER NOT NULL,
                        speaker TEXT NOT NULL,
                        response_text TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        PRIMARY KEY (session_id, client_turn_id)
                    )
                """
            if "traces" in norm:
                return """
                    CREATE TABLE IF NOT EXISTS traces (
                        trace_id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        turn_number INTEGER NOT NULL,
                        problem_id TEXT NOT NULL,
                        stage TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        duration_ms REAL NOT NULL,
                        status TEXT NOT NULL,
                        active_speaker TEXT NOT NULL,
                        model TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        total_tokens INTEGER NOT NULL,
                        prompt_tokens INTEGER NOT NULL,
                        completion_tokens INTEGER NOT NULL,
                        user_message TEXT NOT NULL,
                        response_preview TEXT NOT NULL,
                        trace_json TEXT NOT NULL,
                        demo_session INTEGER NOT NULL DEFAULT 0
                    )
                """

        if sqlite_sql.endswith(" FOR UPDATE"):
            return sqlite_sql[: -len(" FOR UPDATE")]

        if "ON DUPLICATE KEY UPDATE" in sqlite_sql:
            head, tail = sqlite_sql.split(" ON DUPLICATE KEY UPDATE ", 1)
            # A catch-all upsert updates only the listed columns, like MySQL; INSERT OR
            # REPLACE would silently reset ownership columns that are not in the SET list.
            assignments = re.sub(r"VALUES\((\w+)\)", r"excluded.\1", tail)
            return f"{head} ON CONFLICT DO UPDATE SET {assignments}"

        if sqlite_sql.startswith("INSERT IGNORE INTO "):
            return sqlite_sql.replace("INSERT IGNORE INTO ", "INSERT OR IGNORE INTO ", 1)

        if sqlite_sql.startswith("DELETE t FROM traces AS t LEFT JOIN"):
            return """
                DELETE FROM traces
                WHERE trace_id NOT IN (
                    SELECT trace_id FROM traces
                    ORDER BY created_at DESC
                    LIMIT ?
                )
            """

        return sqlite_sql

    def fetchone(self) -> tuple[Any, ...] | None:
        row = self._inner.fetchone()
        if row is None:
            return None
        # Simulate MySQL returning Decimal for SUM(...) aggregates
        if self._recorded_sql and "COALESCE(SUM(total_tokens)" in self._recorded_sql[-1][0]:
            return (
                row[0],
                row[1],
                Decimal(str(row[2])),
                Decimal(str(row[3])),
                Decimal(str(row[4])),
                Decimal(str(row[5])),
            )
        return row

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._inner.fetchall()

    def close(self) -> None:
        self._inner.close()


class _FakeMySQLConnection:
    def __init__(
        self,
        shared_sqlite: sqlite3.Connection,
        recorded_sql: list[tuple[str, tuple[Any, ...]]],
    ) -> None:
        self._sqlite = shared_sqlite
        self._recorded_sql = recorded_sql
        self.in_tx = False

    def cursor(self) -> _FakeMySQLCursor:
        return _FakeMySQLCursor(self._sqlite, self._recorded_sql)

    def begin(self) -> None:
        self.in_tx = True

    def commit(self) -> None:
        self._sqlite.commit()
        self.in_tx = False

    def rollback(self) -> None:
        self._sqlite.rollback()
        self.in_tx = False

    def close(self) -> None:
        # Keep in-memory sqlite alive across short-lived connections in the test
        pass


def test_backend_selection_local_uses_sqlite_and_cloud_uses_mysql() -> None:
    local_default = Settings(_env_file=None, deployment_mode="local", database_url="")
    assert local_default.resolved_database_backend == "sqlite"
    assert resolve_persistence_backend(cfg=local_default) == ("sqlite", None)

    # Even if DATABASE_URL is present in local mode, localhost stays on SQLite
    local_with_url = Settings(
        _env_file=None,
        deployment_mode="local",
        database_url="mysql+pymysql://user:secret@10.0.1.50:3306/designdojo",
    )
    assert local_with_url.resolved_database_backend == "sqlite"
    assert resolve_persistence_backend(cfg=local_with_url) == ("sqlite", None)

    # Cloud without DATABASE_URL falls back cleanly to SQLite
    cloud_no_url = Settings(_env_file=None, deployment_mode="cloud", database_url="")
    assert cloud_no_url.resolved_database_backend == "sqlite"
    assert resolve_persistence_backend(cfg=cloud_no_url) == ("sqlite", None)

    # Cloud with MySQL DATABASE_URL switches to MySQL
    cloud_mysql = Settings(
        _env_file=None,
        deployment_mode="cloud",
        database_url="mysql+pymysql://user:s3cr%40t@10.0.1.50:3307/designdojo?ssl_mode=REQUIRED",
    )
    assert cloud_mysql.resolved_database_backend == "mysql"
    backend, mysql_cfg = resolve_persistence_backend(cfg=cloud_mysql)
    assert backend == "mysql"
    assert mysql_cfg is not None
    assert mysql_cfg.host == "10.0.1.50"
    assert mysql_cfg.port == 3307
    assert mysql_cfg.user == "user"
    assert mysql_cfg.password == "s3cr@t"
    assert mysql_cfg.database == "designdojo"
    assert mysql_cfg.ssl_mode == "REQUIRED"
    assert mysql_cfg.safe_dsn == "mysql://10.0.1.50:3307/designdojo"

    # Explicit db_path always forces SQLite (preserves test isolation)
    assert resolve_persistence_backend(cfg=cloud_mysql, db_path=Path("tmp.db")) == ("sqlite", None)


def test_parse_mysql_url_validation() -> None:
    cfg = parse_mysql_url("mysql://admin:pw@db.internal/designdojo")
    assert cfg.port == 3306
    assert cfg.safe_dsn == "mysql://db.internal:3306/designdojo"

    with pytest.raises(ValueError, match="scheme"):
        parse_mysql_url("postgresql://user:pw@localhost/db")
    with pytest.raises(ValueError, match="host"):
        parse_mysql_url("mysql:///designdojo")
    with pytest.raises(ValueError, match="database"):
        parse_mysql_url("mysql://user:pw@10.0.1.50:3306")


def test_checkpointer_mysql_roundtrip_and_concurrency(monkeypatch: pytest.MonkeyPatch) -> None:
    backing = sqlite3.connect(":memory:")
    recorded_sql: list[tuple[str, tuple[Any, ...]]] = []
    connect_calls: list[dict[str, Any]] = []

    def fake_connect(**kwargs: Any) -> _FakeMySQLConnection:
        connect_calls.append(kwargs)
        return _FakeMySQLConnection(backing, recorded_sql)

    monkeypatch.setattr(pymysql, "connect", fake_connect)

    cp = InterviewCheckpointer(
        database_url="mysql+pymysql://designdojo:SecretPass123!@10.0.1.50:3306/designdojo"
    )
    assert cp.backend == "mysql"
    assert cp.db_path is None
    assert connect_calls[0]["host"] == "10.0.1.50"
    assert connect_calls[0]["database"] == "designdojo"

    s1 = InterviewState(problem="url-shortener", turnCount=1, stage="CLARIFYING")
    cp.save_state("sess-1", s1, expected_turn=0)

    s2 = InterviewState(problem="url-shortener", turnCount=2, stage="HIGH_LEVEL")
    cp.save_state("sess-1", s2, expected_turn=1)

    # Stale expected_turn must raise SessionConcurrencyError via SELECT ... FOR UPDATE
    with pytest.raises(SessionConcurrencyError):
        cp.save_state("sess-1", s2, expected_turn=1)

    assert any("FOR UPDATE" in sql for sql, _ in recorded_sql)
    assert any("ON DUPLICATE KEY UPDATE" in sql for sql, _ in recorded_sql)

    latest = cp.get_latest_state("sess-1")
    assert latest is not None
    assert latest.turnCount == 2
    assert latest.stage == "HIGH_LEVEL"

    cp.save_idempotent_turn("sess-1", "client-1", 2, "architect", "Use consistent hashing.")
    cp.save_idempotent_turn("sess-1", "client-1", 2, "architect", "Duplicate ignored.")
    idem = cp.get_idempotent_turn("sess-1", "client-1")
    assert idem == {
        "turn_count": 2,
        "speaker": "architect",
        "response_text": "Use consistent hashing.",
    }
    assert any("INSERT IGNORE" in sql for sql, _ in recorded_sql)

    # Add turns 3..5 and compact with vacuum=True (must NOT run SQLite VACUUM on MySQL)
    for t in (3, 4, 5):
        cp.save_state("sess-1", InterviewState(problem="url-shortener", turnCount=t))
    deleted = cp.compact_checkpoints("sess-1", keep_last_n=1, vacuum=True)
    assert deleted == 3
    assert not any("VACUUM" in sql.upper() for sql, _ in recorded_sql)

    purged = cp.delete_session("sess-1")
    assert purged == {
        "deleted_checkpoints": 2,
        "deleted_active_sessions": 1,
        "deleted_idempotency": 1,
    }
    backing.close()


def test_trace_store_mysql_roundtrip_and_safe_location(monkeypatch: pytest.MonkeyPatch) -> None:
    backing = sqlite3.connect(":memory:")
    recorded_sql: list[tuple[str, tuple[Any, ...]]] = []

    def fake_connect(**kwargs: Any) -> _FakeMySQLConnection:
        return _FakeMySQLConnection(backing, recorded_sql)

    monkeypatch.setattr(pymysql, "connect", fake_connect)

    store = LocalTraceStore(
        database_url="mysql+pymysql://admin:SuperSecretPwd!@10.0.1.50:3306/designdojo"
    )
    assert store.backend == "mysql"
    assert store.db_path is None
    assert store.db_location == "mysql://10.0.1.50:3306/designdojo"
    assert "SuperSecretPwd" not in store.db_location

    for idx in range(1, 4):
        store.save_trace(
            Trace(
                trace_id=f"tr-{idx}",
                session_id="sess-mysql",
                turn_number=idx,
                problem_id="url-shortener",
                stage="HIGH_LEVEL",
                created_at=f"2026-12-01T00:00:0{idx}Z",
                duration_ms=100.0 + idx,
                status="OK",
                active_speaker="architect",
                model="mock-model",
                provider="mock",
                total_tokens=50,
                prompt_tokens=30,
                completion_tokens=20,
                user_message=f"msg {idx}",
                response_preview=f"resp {idx}",
            )
        )

    fetched = store.get_trace("tr-2")
    assert fetched is not None
    assert fetched.trace_id == "tr-2"

    listed = store.list_traces(session_id="sess-mysql", limit=10)
    assert len(listed) == 3
    assert isinstance(listed[0], dict)
    assert listed[0]["trace_id"] == "tr-3"

    stats = store.get_stats()
    # Ensure Decimal sums from MySQL are converted to native int/float for JSON serialization
    assert json.dumps(stats)
    assert stats["total_traces"] == 3
    assert stats["total_tokens"] == 150
    assert stats["db_location"] == "mysql://10.0.1.50:3306/designdojo"

    pruned = store.prune_old_traces(keep_last_n=1, vacuum=True)
    assert pruned == 2
    assert any("LEFT JOIN" in sql for sql, _ in recorded_sql)
    assert not any("VACUUM" in sql.upper() for sql, _ in recorded_sql)

    cleared = store.clear_traces("sess-mysql")
    assert cleared == 1
    backing.close()


def test_checkpointer_list_sessions_sqlite_and_mysql(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sqlite_cp = InterviewCheckpointer(db_path=str(tmp_path / "sessions.db"))
    sqlite_cp.save_state(
        "s-open",
        InterviewState(
            problem="url-shortener",
            turnCount=2,
            stage="HIGH_LEVEL",
            target_belt="green",
            messages=[
                ChatMessage(
                    role="user",
                    sender="candidate",
                    content="We should partition by short code hash.",
                    original_content="Ta nên phân vùng theo hash của mã ngắn.",
                )
            ],
        ),
    )
    sqlite_cp.save_state(
        "s-done",
        InterviewState(
            problem="rate-limiter",
            turnCount=8,
            stage="WRAP_UP",
            finalScorecard=ScorecardResult(total_score=84, belt="blue", status="complete"),
            messages=[
                ChatMessage(role="user", sender="candidate", content="Token bucket in Redis.")
            ],
        ),
    )

    all_rows = sqlite_cp.list_sessions()
    assert len(all_rows) == 2
    by_id = {row["session_id"]: row for row in all_rows}
    assert by_id["s-open"]["completed"] is False
    assert by_id["s-open"]["belt"] == "green"
    assert by_id["s-open"]["preview"] == "Ta nên phân vùng theo hash của mã ngắn."
    assert by_id["s-done"]["completed"] is True
    assert by_id["s-done"]["score"] == 84
    assert by_id["s-done"]["belt"] == "blue"

    filtered = sqlite_cp.list_sessions(session_ids=["s-open"])
    assert [r["session_id"] for r in filtered] == ["s-open"]
    assert sqlite_cp.list_sessions(session_ids=[]) == []

    # Same query path against fake MySQL backend
    backing = sqlite3.connect(":memory:")
    recorded_sql: list[tuple[str, tuple[Any, ...]]] = []
    monkeypatch.setattr(
        pymysql,
        "connect",
        lambda **kwargs: _FakeMySQLConnection(backing, recorded_sql),
    )
    mysql_cp = InterviewCheckpointer(
        database_url="mysql+pymysql://designdojo:SecretPass123!@10.0.1.50:3306/designdojo"
    )
    mysql_cp.save_state(
        "m-1",
        InterviewState(
            problem="chat-system",
            turnCount=3,
            stage="DEEP_DIVE",
            messages=[ChatMessage(role="user", sender="candidate", content="Use WebSockets.")],
        ),
    )
    m_rows = mysql_cp.list_sessions(session_ids=["m-1", "missing"])
    assert len(m_rows) == 1
    assert m_rows[0]["session_id"] == "m-1"
    assert m_rows[0]["preview"] == "Use WebSockets."
    backing.close()
