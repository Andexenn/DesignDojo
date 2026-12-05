from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from designdojo.config import settings
from designdojo.core.db import open_db_connection, resolve_persistence_backend
from designdojo.core.sanitizer import (
    redact_secrets,
    redact_secrets_in_obj,
    sanitize_str,
    sanitize_unicode,
)
from designdojo.observability.models import Trace

logger = logging.getLogger("designdojo.observability")


def _extract_trace_guard_telemetry(
    spans: list[dict[str, Any]],
) -> tuple[bool, bool, list[str]]:
    """Extracts `(has_guard, rescued, violations)` once per trace from span attributes."""
    ordered = sorted(
        spans,
        key=lambda sp: 0 if sp.get("name") == "moderator.decide" else 1,
    )
    guard_keys = (
        "output_guard_repaired",
        "output_guard_retries",
        "output_guard_violations",
        "output_guard_initial_violations",
        "output_guard_passed",
    )
    for sp in ordered:
        attrs = sp.get("attributes")
        if not isinstance(attrs, dict) or not any(k in attrs for k in guard_keys):
            continue
        repaired = bool(attrs.get("output_guard_repaired", False))
        retries = int(attrs.get("output_guard_retries", 0) or 0)
        initial_v = [str(v) for v in (attrs.get("output_guard_initial_violations") or [])]
        final_v = [str(v) for v in (attrs.get("output_guard_violations") or [])]
        merged = list(dict.fromkeys([*initial_v, *final_v]))
        rescued = repaired or retries > 0 or bool(merged)
        return True, rescued, merged
    return False, False, []


def _resolve_db_path() -> Path:
    raw_path = getattr(settings, "traces_db_path", "data/observability/traces.db")
    target_path = Path(raw_path).resolve()
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            target_path.parent.chmod(0o700)
        except Exception:
            pass
        # Test touch and SQLite connect to confirm writability
        test_file = target_path.parent / ".write_test"
        test_file.touch(exist_ok=True)
        test_file.unlink(missing_ok=True)
        return target_path
    except Exception:
        fallback = settings.resolved_traces_fallback_path
        fallback.parent.mkdir(parents=True, exist_ok=True)
        try:
            fallback.parent.chmod(0o700)
        except Exception:
            pass
        return fallback


class LocalTraceStore:
    """Thread-safe trace storage supporting SQLite (local) and MySQL HeatWave (cloud)."""

    def __init__(
        self,
        db_path: Path | None = None,
        *,
        database_url: str | None = None,
    ) -> None:
        self.backend, self._mysql_config = resolve_persistence_backend(
            db_path=db_path,
            database_url=database_url,
        )
        if self.backend == "sqlite":
            self.db_path: Path | None = Path(db_path) if db_path is not None else _resolve_db_path()
        else:
            self.db_path = None
        self._init_db()

    @property
    def db_location(self) -> str:
        """Returns a credential-safe storage location string for observability stats."""
        if self.backend == "mysql" and self._mysql_config is not None:
            return self._mysql_config.safe_dsn
        return str(self.db_path)

    def _connect(self, db_path: Path | None = None):
        return open_db_connection(
            self.backend,
            db_path=db_path or self.db_path,
            mysql_cfg=self._mysql_config,
        )

    def _init_db(self) -> None:
        try:
            if self.backend == "sqlite":
                assert self.db_path is not None
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
                with self._connect() as conn:
                    conn.execute_rowcount(
                        """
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
                            trace_json TEXT NOT NULL
                        )
                        """
                    )
                    columns = {
                        str(row[1])
                        for row in conn.fetchall("PRAGMA table_info(traces)")
                    }
                    if "demo_session" not in columns:
                        conn.execute_rowcount(
                            "ALTER TABLE traces ADD COLUMN demo_session INTEGER NOT NULL DEFAULT 0"
                        )
                    conn.execute_rowcount(
                        "CREATE INDEX IF NOT EXISTS idx_traces_session ON traces(session_id)"
                    )
                    conn.execute_rowcount(
                        "CREATE INDEX IF NOT EXISTS idx_traces_created ON traces(created_at DESC)"
                    )
                    conn.commit()
                try:
                    self.db_path.chmod(0o600)
                except Exception:
                    pass
            else:
                with self._connect() as conn:
                    conn.execute_rowcount(
                        """
                        CREATE TABLE IF NOT EXISTS traces (
                            trace_id VARCHAR(128) NOT NULL,
                            session_id VARCHAR(128) NOT NULL,
                            turn_number INT NOT NULL,
                            problem_id VARCHAR(128) NOT NULL,
                            stage VARCHAR(64) NOT NULL,
                            created_at VARCHAR(64) NOT NULL,
                            duration_ms DOUBLE NOT NULL,
                            status VARCHAR(32) NOT NULL,
                            active_speaker VARCHAR(64) NOT NULL,
                            model VARCHAR(128) NOT NULL,
                            provider VARCHAR(64) NOT NULL,
                            total_tokens INT NOT NULL,
                            prompt_tokens INT NOT NULL,
                            completion_tokens INT NOT NULL,
                            user_message TEXT NOT NULL,
                            response_preview TEXT NOT NULL,
                            trace_json LONGTEXT NOT NULL,
                            demo_session TINYINT NOT NULL DEFAULT 0,
                            PRIMARY KEY (trace_id),
                            INDEX idx_traces_session (session_id),
                            INDEX idx_traces_created (created_at)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                        """
                    )
                    conn.commit()
        except Exception as e:
            logger.warning("Could not initialize trace db at %s: %s", self.db_location, e)

    def _write_trace(
        self,
        db_path: Path | None,
        trace: Trace,
        preview: str,
        trace_json: str,
    ) -> None:
        if self.backend == "mysql":
            sql = """
                INSERT INTO traces (
                    trace_id, session_id, turn_number, problem_id, stage,
                    created_at, duration_ms, status, active_speaker,
                    model, provider, total_tokens, prompt_tokens,
                    completion_tokens, user_message, response_preview, trace_json,
                    demo_session
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON DUPLICATE KEY UPDATE
                    session_id = VALUES(session_id),
                    turn_number = VALUES(turn_number),
                    problem_id = VALUES(problem_id),
                    stage = VALUES(stage),
                    created_at = VALUES(created_at),
                    duration_ms = VALUES(duration_ms),
                    status = VALUES(status),
                    active_speaker = VALUES(active_speaker),
                    model = VALUES(model),
                    provider = VALUES(provider),
                    total_tokens = VALUES(total_tokens),
                    prompt_tokens = VALUES(prompt_tokens),
                    completion_tokens = VALUES(completion_tokens),
                    user_message = VALUES(user_message),
                    response_preview = VALUES(response_preview),
                    trace_json = VALUES(trace_json),
                    demo_session = VALUES(demo_session)
            """
        else:
            sql = """
                INSERT OR REPLACE INTO traces (
                    trace_id, session_id, turn_number, problem_id, stage,
                    created_at, duration_ms, status, active_speaker,
                    model, provider, total_tokens, prompt_tokens,
                    completion_tokens, user_message, response_preview, trace_json,
                    demo_session
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """

        with self._connect(db_path) as conn:
            conn.execute_rowcount(
                sql,
                (
                    sanitize_str(trace.trace_id),
                    sanitize_str(trace.session_id),
                    trace.turn_number,
                    sanitize_str(trace.problem_id),
                    sanitize_str(trace.stage),
                    sanitize_str(trace.created_at),
                    trace.duration_ms,
                    sanitize_str(trace.status),
                    sanitize_str(trace.active_speaker),
                    sanitize_str(trace.model),
                    sanitize_str(trace.provider),
                    trace.total_tokens,
                    trace.prompt_tokens,
                    trace.completion_tokens,
                    redact_secrets(trace.user_message),
                    redact_secrets(preview),
                    redact_secrets(trace_json),
                    1 if trace.demo_session else 0,
                ),
            )
            conn.commit()
        if db_path is not None:
            try:
                db_path.chmod(0o600)
            except Exception:
                pass

    def save_trace(self, trace: Trace) -> None:
        """Persists a complete execution trace into the active storage backend."""
        try:
            clean_dump = redact_secrets_in_obj(sanitize_unicode(trace.model_dump()))
            trace_json = json.dumps(clean_dump)
            preview = redact_secrets(
                trace.response_preview or (trace.user_message[:100] if trace.user_message else "")
            )

            try:
                self._write_trace(self.db_path, trace, preview, trace_json)
            except Exception as e:
                if self.backend == "mysql":
                    # Observability telemetry must NEVER crash an active interview session
                    logger.error(
                        "Failed to persist observability trace to %s: %s",
                        self.db_location,
                        e,
                    )
                    return

                logger.warning(
                    "Failed to save trace to primary db %s: %s. Attempting fallback.",
                    self.db_path,
                    e,
                )
                try:
                    fallback_path = settings.resolved_traces_fallback_path
                    fallback_path.parent.mkdir(parents=True, exist_ok=True)
                    if fallback_path != self.db_path:
                        self.db_path = fallback_path
                        self._init_db()
                        self._write_trace(self.db_path, trace, preview, trace_json)
                except Exception as e2:
                    # Observability telemetry must NEVER crash an active interview session
                    logger.error("Failed to persist observability trace: %s", e2)
        except Exception as outer_err:
            logger.error("Failed to prepare or persist trace: %s", outer_err)

    def get_trace(self, trace_id: str) -> Trace | None:
        """Retrieves and deserializes a single trace by ID."""
        with self._connect() as conn:
            row = conn.fetchone("SELECT trace_json FROM traces WHERE trace_id = ?", (trace_id,))
            if not row:
                return None
            return Trace.model_validate(json.loads(row[0]))

    def list_traces(
        self,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
        session_ids: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Lists recent traces matching optional session/status filters."""
        query = """
            SELECT trace_id, session_id, turn_number, problem_id, stage,
                   created_at, duration_ms, status, active_speaker,
                   model, provider, total_tokens, prompt_tokens,
                   completion_tokens, user_message, response_preview, demo_session
            FROM traces
        """
        conditions: list[str] = []
        params: list[Any] = []

        if session_id:
            conditions.append("session_id = ?")
            params.append(session_id)
        if session_ids is not None:
            clean_ids = [str(sid) for sid in session_ids if str(sid).strip()]
            if not clean_ids:
                return []
            placeholders = ", ".join("?" for _ in clean_ids)
            conditions.append(f"session_id IN ({placeholders})")
            params.extend(clean_ids)
        if status:
            conditions.append("status = ?")
            params.append(status)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self._connect() as conn:
            return conn.fetchall_dicts(query, params)

    def get_stats(self, session_ids: Sequence[str] | None = None) -> dict[str, Any]:
        """Calculates observability summary metrics, optionally scoped to owned sessions."""
        scope_sql = ""
        scope_params: list[Any] = []
        if session_ids is not None:
            clean_ids = [str(sid) for sid in session_ids if str(sid).strip()]
            if not clean_ids:
                return self._empty_stats()
            placeholders = ", ".join("?" for _ in clean_ids)
            scope_sql = f" AND session_id IN ({placeholders})"
            scope_params = clean_ids

        with self._connect() as conn:
            # Global counts & averages (cast explicitly because MySQL SUM/AVG return Decimal)
            row = conn.fetchone(
                f"""
                SELECT COUNT(*),
                       COALESCE(AVG(duration_ms), 0.0),
                       COALESCE(SUM(total_tokens), 0),
                       COALESCE(SUM(prompt_tokens), 0),
                       COALESCE(SUM(completion_tokens), 0),
                       COALESCE(SUM(CASE WHEN status != 'OK' THEN 1 ELSE 0 END), 0)
                FROM traces
                WHERE demo_session = 0{scope_sql}
                """,
                scope_params,
            ) or (0, 0.0, 0, 0, 0, 0)
            total_traces = int(row[0] or 0)
            avg_duration_ms = round(float(row[1] or 0.0), 1)
            total_tokens = int(row[2] or 0)
            total_prompt_tokens = int(row[3] or 0)
            total_completion_tokens = int(row[4] or 0)
            error_count = int(row[5] or 0)

            # Speaker distribution
            speaker_rows = conn.fetchall(
                f"""
                SELECT active_speaker, COUNT(*)
                FROM traces
                WHERE active_speaker != '' AND demo_session = 0{scope_sql}
                GROUP BY active_speaker
                ORDER BY COUNT(*) DESC
                """,
                scope_params,
            )
            speakers = {str(r[0]): int(r[1]) for r in speaker_rows}

            # Provider distribution
            provider_rows = conn.fetchall(
                f"""
                SELECT provider, COUNT(*)
                FROM traces
                WHERE provider != '' AND demo_session = 0{scope_sql}
                GROUP BY provider
                ORDER BY COUNT(*) DESC
                """,
                scope_params,
            )
            providers = {str(r[0]): int(r[1]) for r in provider_rows}

            # Aggregate OutputGuard telemetry across saved traces
            trace_rows = conn.fetchall(
                f"SELECT trace_json FROM traces WHERE demo_session = 0{scope_sql}",
                scope_params,
            )
            guard_turns = 0
            guard_rescued_turns = 0
            guard_violations: dict[str, int] = {}
            for (raw_json,) in trace_rows:
                try:
                    parsed = json.loads(raw_json)
                except Exception:
                    continue
                has_guard, rescued, merged_v = _extract_trace_guard_telemetry(
                    parsed.get("spans") or []
                )
                if not has_guard:
                    continue
                guard_turns += 1
                if rescued:
                    guard_rescued_turns += 1
                for v in merged_v:
                    guard_violations[v] = guard_violations.get(v, 0) + 1

            guard_rescue_rate = (
                round(guard_rescued_turns / guard_turns * 100, 1) if guard_turns > 0 else 0.0
            )

            return {
                "total_traces": total_traces,
                "error_count": error_count,
                "success_rate": (
                    round((total_traces - error_count) / total_traces * 100, 1)
                    if total_traces > 0
                    else 100.0
                ),
                "avg_duration_ms": avg_duration_ms,
                "total_tokens": total_tokens,
                "total_prompt_tokens": total_prompt_tokens,
                "total_completion_tokens": total_completion_tokens,
                "guard_turns": guard_turns,
                "guard_rescued_turns": guard_rescued_turns,
                "guard_rescue_rate": guard_rescue_rate,
                "guard_violations": dict(
                    sorted(guard_violations.items(), key=lambda kv: (-kv[1], kv[0]))
                ),
                "speakers": speakers,
                "providers": providers,
                "db_location": self.db_location,
            }

    def _empty_stats(self) -> dict[str, Any]:
        """Zeroed stats shape for callers that own no sessions yet."""
        return {
            "total_traces": 0,
            "error_count": 0,
            "success_rate": 100.0,
            "avg_duration_ms": 0.0,
            "total_tokens": 0,
            "total_prompt_tokens": 0,
            "total_completion_tokens": 0,
            "guard_turns": 0,
            "guard_rescued_turns": 0,
            "guard_rescue_rate": 0.0,
            "guard_violations": {},
            "speakers": {},
            "providers": {},
            "db_location": self.db_location,
        }

    def clear_traces(
        self,
        session_id: str | None = None,
        *,
        session_ids: Sequence[str] | None = None,
    ) -> int:
        """Deletes traces for one session, a set of sessions, or everything."""
        conditions: list[str] = []
        params: list[Any] = []
        if session_id:
            conditions.append("session_id = ?")
            params.append(session_id)
        if session_ids is not None:
            clean_ids = [str(sid) for sid in session_ids if str(sid).strip()]
            if not clean_ids:
                return 0
            placeholders = ", ".join("?" for _ in clean_ids)
            conditions.append(f"session_id IN ({placeholders})")
            params.extend(clean_ids)

        where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as conn:
            deleted = conn.execute_rowcount(f"DELETE FROM traces{where_clause}", params)
            conn.commit()
            return deleted

    def clear_traces_after_turn(self, session_id: str, turn_count: int) -> int:
        """Deletes traces for turns later than ``turn_count`` after a rewind."""
        with self._connect() as conn:
            deleted = conn.execute_rowcount(
                "DELETE FROM traces WHERE session_id = ? AND turn_number > ?",
                (session_id, turn_count),
            )
            conn.commit()
            return deleted

    def prune_old_traces(self, keep_last_n: int | None = None, vacuum: bool = False) -> int:
        """Retains only the most recent N traces and optionally compacts SQLite storage."""
        keep_n = max(
            1,
            settings.traces_keep_last_n if keep_last_n is None else keep_last_n,
        )
        with self._connect() as conn:
            if self.backend == "mysql":
                deleted = conn.execute_rowcount(
                    """
                    DELETE t FROM traces AS t
                    LEFT JOIN (
                        SELECT trace_id FROM traces
                        ORDER BY created_at DESC
                        LIMIT ?
                    ) AS keep_rows ON t.trace_id = keep_rows.trace_id
                    WHERE keep_rows.trace_id IS NULL
                    """,
                    (keep_n,),
                )
            else:
                deleted = conn.execute_rowcount(
                    """
                    DELETE FROM traces
                    WHERE trace_id NOT IN (
                        SELECT trace_id FROM traces
                        ORDER BY created_at DESC
                        LIMIT ?
                    )
                    """,
                    (keep_n,),
                )
            conn.commit()
            if vacuum and deleted > 0 and self.backend == "sqlite":
                conn.execute_rowcount("VACUUM")
            return deleted


trace_store = LocalTraceStore()
