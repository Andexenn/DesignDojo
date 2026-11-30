from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from designdojo.config import settings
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
    """Thread-safe local SQLite storage for observability traces and spans."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or _resolve_db_path()
        self._init_db()

    @contextmanager
    def _connect(self, db_path: Path | None = None):
        target = db_path or self.db_path
        conn = sqlite3.connect(target)
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as conn:
                conn.execute(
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
                conn.execute("CREATE INDEX IF NOT EXISTS idx_traces_session ON traces(session_id)")
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_traces_created ON traces(created_at DESC)"
                )
                conn.commit()
            try:
                self.db_path.chmod(0o600)
            except Exception:
                pass
        except Exception as e:
            logger.warning("Could not initialize trace db at %s: %s", self.db_path, e)

    def _write_trace(self, db_path: Path, trace: Trace, preview: str, trace_json: str) -> None:
        with self._connect(db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO traces (
                    trace_id, session_id, turn_number, problem_id, stage,
                    created_at, duration_ms, status, active_speaker,
                    model, provider, total_tokens, prompt_tokens,
                    completion_tokens, user_message, response_preview, trace_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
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
                ),
            )
            conn.commit()
        try:
            db_path.chmod(0o600)
        except Exception:
            pass

    def save_trace(self, trace: Trace) -> None:
        """Persists a complete execution trace into SQLite."""
        try:
            clean_dump = redact_secrets_in_obj(sanitize_unicode(trace.model_dump()))
            trace_json = json.dumps(clean_dump)
            preview = redact_secrets(
                trace.response_preview or (trace.user_message[:100] if trace.user_message else "")
            )

            try:
                self._write_trace(self.db_path, trace, preview, trace_json)
            except Exception as e:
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
            cursor = conn.cursor()
            cursor.execute("SELECT trace_json FROM traces WHERE trace_id = ?", (trace_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return Trace.model_validate(json.loads(row[0]))

    def list_traces(
        self,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Lists recent traces matching optional filters."""
        query = """
            SELECT trace_id, session_id, turn_number, problem_id, stage,
                   created_at, duration_ms, status, active_speaker,
                   model, provider, total_tokens, prompt_tokens,
                   completion_tokens, user_message, response_preview
            FROM traces
        """
        conditions: list[str] = []
        params: list[Any] = []

        if session_id:
            conditions.append("session_id = ?")
            params.append(session_id)
        if status:
            conditions.append("status = ?")
            params.append(status)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def get_stats(self) -> dict[str, Any]:
        """Calculates aggregated observability summary metrics."""
        with self._connect() as conn:
            cursor = conn.cursor()

            # Global counts & averages
            cursor.execute(
                """
                SELECT COUNT(*),
                       COALESCE(AVG(duration_ms), 0.0),
                       COALESCE(SUM(total_tokens), 0),
                       COALESCE(SUM(prompt_tokens), 0),
                       COALESCE(SUM(completion_tokens), 0),
                       SUM(CASE WHEN status != 'OK' THEN 1 ELSE 0 END)
                FROM traces
                """
            )
            row = cursor.fetchone()
            total_traces = row[0] or 0
            avg_duration_ms = round(row[1] or 0.0, 1)
            total_tokens = row[2] or 0
            total_prompt_tokens = row[3] or 0
            total_completion_tokens = row[4] or 0
            error_count = row[5] or 0

            # Speaker distribution
            cursor.execute(
                """
                SELECT active_speaker, COUNT(*)
                FROM traces
                WHERE active_speaker != ''
                GROUP BY active_speaker
                ORDER BY COUNT(*) DESC
                """
            )
            speakers = {r[0]: r[1] for r in cursor.fetchall()}

            # Provider distribution
            cursor.execute(
                """
                SELECT provider, COUNT(*)
                FROM traces
                WHERE provider != ''
                GROUP BY provider
                ORDER BY COUNT(*) DESC
                """
            )
            providers = {r[0]: r[1] for r in cursor.fetchall()}

            # Aggregate OutputGuard telemetry across saved traces
            cursor.execute("SELECT trace_json FROM traces")
            guard_turns = 0
            guard_rescued_turns = 0
            guard_violations: dict[str, int] = {}
            for (raw_json,) in cursor.fetchall():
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
                "db_location": str(self.db_path),
            }

    def clear_traces(self, session_id: str | None = None) -> int:
        """Deletes traces from local storage."""
        with self._connect() as conn:
            cursor = conn.cursor()
            if session_id:
                cursor.execute("DELETE FROM traces WHERE session_id = ?", (session_id,))
            else:
                cursor.execute("DELETE FROM traces")
            conn.commit()
            return cursor.rowcount

    def prune_old_traces(self, keep_last_n: int | None = None, vacuum: bool = False) -> int:
        """Retains only the most recent N traces and optionally compacts SQLite storage."""
        keep_n = max(
            1,
            settings.traces_keep_last_n if keep_last_n is None else keep_last_n,
        )
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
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
            deleted = cursor.rowcount
            conn.commit()
            if vacuum and deleted > 0:
                conn.execute("VACUUM")
            return deleted


trace_store = LocalTraceStore()
