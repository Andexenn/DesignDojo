from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from designdojo.config import settings
from designdojo.core.db import open_db_connection, resolve_persistence_backend
from designdojo.models.state import InterviewState


class SessionConcurrencyError(RuntimeError):
    """Raised when a concurrent turn write conflicts with the latest saved turn_count."""


class InterviewCheckpointer:
    def __init__(
        self,
        db_path: str | None = None,
        *,
        database_url: str | None = None,
    ):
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
        if self.backend == "sqlite":
            assert self.db_path is not None
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            ddl = (
                """
                CREATE TABLE IF NOT EXISTS interview_checkpoints (
                    session_id TEXT NOT NULL,
                    turn_count INTEGER NOT NULL,
                    stage TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (session_id, turn_count)
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS interview_active_sessions (
                    session_id TEXT PRIMARY KEY,
                    problem TEXT NOT NULL,
                    current_turn INTEGER NOT NULL,
                    current_stage TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS interview_idempotency (
                    session_id TEXT NOT NULL,
                    client_turn_id TEXT NOT NULL,
                    turn_count INTEGER NOT NULL,
                    speaker TEXT NOT NULL,
                    response_text TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (session_id, client_turn_id)
                )
                """,
            )
        else:
            ddl = (
                """
                CREATE TABLE IF NOT EXISTS interview_checkpoints (
                    session_id VARCHAR(128) NOT NULL,
                    turn_count INT NOT NULL,
                    stage VARCHAR(64) NOT NULL,
                    state_json LONGTEXT NOT NULL,
                    created_at VARCHAR(64) NOT NULL,
                    PRIMARY KEY (session_id, turn_count)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """,
                """
                CREATE TABLE IF NOT EXISTS interview_active_sessions (
                    session_id VARCHAR(128) NOT NULL,
                    problem TEXT NOT NULL,
                    current_turn INT NOT NULL,
                    current_stage VARCHAR(64) NOT NULL,
                    updated_at VARCHAR(64) NOT NULL,
                    PRIMARY KEY (session_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """,
                """
                CREATE TABLE IF NOT EXISTS interview_idempotency (
                    session_id VARCHAR(128) NOT NULL,
                    client_turn_id VARCHAR(128) NOT NULL,
                    turn_count INT NOT NULL,
                    speaker VARCHAR(64) NOT NULL,
                    response_text LONGTEXT NOT NULL,
                    created_at VARCHAR(64) NOT NULL,
                    PRIMARY KEY (session_id, client_turn_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """,
            )

        with self._connect() as conn:
            if self.backend == "sqlite":
                conn.execute_rowcount("PRAGMA journal_mode = WAL")
            for stmt in ddl:
                conn.execute_rowcount(stmt)
            conn.commit()

    def save_state(
        self,
        session_id: str,
        state: InterviewState,
        *,
        expected_turn: int | None = None,
    ) -> None:
        now = datetime.now(UTC).isoformat()
        state_dict = state.model_dump()
        state_json = json.dumps(state_dict)

        with self._connect() as conn:
            if expected_turn is not None:
                conn.begin_transaction()
                lock_clause = " FOR UPDATE" if self.backend == "mysql" else ""
                row = conn.fetchone(
                    "SELECT current_turn FROM interview_active_sessions "
                    f"WHERE session_id = ?{lock_clause}",
                    (session_id,),
                )
                if row is not None and int(row[0]) != expected_turn:
                    conn.rollback()
                    raise SessionConcurrencyError(
                        f"Concurrent write on session '{session_id}': "
                        f"expected turn {expected_turn}, found {row[0]}."
                    )

            if self.backend == "mysql":
                cp_sql = """
                    INSERT INTO interview_checkpoints
                    (session_id, turn_count, stage, state_json, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON DUPLICATE KEY UPDATE
                        stage = VALUES(stage),
                        state_json = VALUES(state_json),
                        created_at = VALUES(created_at)
                """
                active_sql = """
                    INSERT INTO interview_active_sessions
                    (session_id, problem, current_turn, current_stage, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON DUPLICATE KEY UPDATE
                        problem = VALUES(problem),
                        current_turn = VALUES(current_turn),
                        current_stage = VALUES(current_stage),
                        updated_at = VALUES(updated_at)
                """
            else:
                cp_sql = """
                    INSERT OR REPLACE INTO interview_checkpoints
                    (session_id, turn_count, stage, state_json, created_at)
                    VALUES (?, ?, ?, ?, ?)
                """
                active_sql = """
                    INSERT OR REPLACE INTO interview_active_sessions
                    (session_id, problem, current_turn, current_stage, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                """

            conn.execute_rowcount(
                cp_sql,
                (session_id, state.turnCount, state.stage, state_json, now),
            )
            conn.execute_rowcount(
                active_sql,
                (session_id, state.problem, state.turnCount, state.stage, now),
            )
            conn.commit()

    def get_state_at_turn(self, session_id: str, turn_count: int) -> InterviewState | None:
        with self._connect() as conn:
            row = conn.fetchone(
                """
                SELECT state_json FROM interview_checkpoints
                WHERE session_id = ? AND turn_count = ?
                LIMIT 1
                """,
                (session_id, turn_count),
            )
            if not row:
                return None
            return InterviewState.model_validate(json.loads(row[0]))

    def get_idempotent_turn(
        self,
        session_id: str,
        client_turn_id: str,
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.fetchone(
                """
                SELECT turn_count, speaker, response_text FROM interview_idempotency
                WHERE session_id = ? AND client_turn_id = ?
                LIMIT 1
                """,
                (session_id, client_turn_id),
            )
            if not row:
                return None
            return {
                "turn_count": int(row[0]),
                "speaker": str(row[1]),
                "response_text": str(row[2]),
            }

    def save_idempotent_turn(
        self,
        session_id: str,
        client_turn_id: str,
        turn_count: int,
        speaker: str,
        response_text: str,
    ) -> None:
        now = datetime.now(UTC).isoformat()
        insert_verb = "INSERT IGNORE" if self.backend == "mysql" else "INSERT OR IGNORE"
        with self._connect() as conn:
            conn.execute_rowcount(
                f"""
                {insert_verb} INTO interview_idempotency
                (session_id, client_turn_id, turn_count, speaker, response_text, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (session_id, client_turn_id, turn_count, speaker, response_text, now),
            )
            conn.commit()

    def get_latest_state(self, session_id: str) -> InterviewState | None:
        with self._connect() as conn:
            row = conn.fetchone(
                """
                SELECT state_json FROM interview_checkpoints
                WHERE session_id = ?
                ORDER BY turn_count DESC
                LIMIT 1
                """,
                (session_id,),
            )
            if not row:
                return None
            data = json.loads(row[0])
            return InterviewState.model_validate(data)

    def list_checkpoints(self, session_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.fetchall(
                """
                SELECT turn_count, stage, created_at FROM interview_checkpoints
                WHERE session_id = ?
                ORDER BY turn_count ASC
                """,
                (session_id,),
            )
            return [
                {"turn_count": row[0], "stage": row[1], "created_at": row[2]}
                for row in rows
            ]

    @staticmethod
    def _extract_session_preview(state_dict: dict[str, Any]) -> tuple[str, int]:
        raw_msgs = state_dict.get("messages")
        if not isinstance(raw_msgs, list):
            return "", 0

        candidate_text = ""
        fallback_text = ""
        for msg in raw_msgs:
            if not isinstance(msg, dict):
                continue
            sender = str(msg.get("sender") or "")
            raw = msg.get("original_content") if sender == "candidate" else None
            content = str(raw or msg.get("content") or "").strip()
            if not content:
                continue
            fallback_text = content
            if sender == "candidate":
                candidate_text = content

        chosen = " ".join((candidate_text or fallback_text).split())
        if len(chosen) > 120:
            chosen = chosen[:117].rstrip() + "..."
        return chosen, len(raw_msgs)

    def list_sessions(
        self,
        *,
        session_ids: Sequence[str] | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Lists active sessions ordered by recency, optionally filtered to specific IDs."""
        eff_limit = max(1, min(int(limit), 100))
        params: list[Any] = []
        where_clause = ""

        if session_ids is not None:
            clean_ids = list(
                dict.fromkeys(
                    sid.strip()
                    for sid in session_ids
                    if isinstance(sid, str) and sid.strip()
                )
            )[:50]
            if not clean_ids:
                return []
            placeholders = ", ".join("?" for _ in clean_ids)
            where_clause = f"WHERE a.session_id IN ({placeholders})"
            params.extend(clean_ids)

        params.append(eff_limit)
        sql = f"""
            SELECT a.session_id, a.problem, a.current_turn, a.current_stage,
                   a.updated_at, c.state_json
            FROM interview_active_sessions AS a
            LEFT JOIN interview_checkpoints AS c
              ON c.session_id = a.session_id AND c.turn_count = a.current_turn
            {where_clause}
            ORDER BY a.updated_at DESC
            LIMIT ?
        """

        with self._connect() as conn:
            rows = conn.fetchall(sql, params)

        summaries: list[dict[str, Any]] = []
        for sid, problem, current_turn, current_stage, updated_at, raw_state in rows:
            state_dict: dict[str, Any] = {}
            if raw_state:
                try:
                    parsed = json.loads(raw_state)
                    if isinstance(parsed, dict):
                        state_dict = parsed
                except Exception:
                    state_dict = {}

            final_sc = state_dict.get("finalScorecard")
            completed = isinstance(final_sc, dict)
            score_raw = final_sc.get("total_score") if completed else None
            score = int(score_raw) if score_raw is not None else None
            belt_raw = (
                final_sc.get("belt") if completed else None
            ) or state_dict.get("target_belt")
            preview, msg_count = self._extract_session_preview(state_dict)

            summaries.append(
                {
                    "session_id": str(sid),
                    "problem_id": str(problem),
                    "stage": str(current_stage),
                    "turn_count": int(current_turn or 0),
                    "updated_at": str(updated_at),
                    "completed": completed,
                    "score": score,
                    "belt": str(belt_raw) if belt_raw else None,
                    "preview": preview,
                    "message_count": msg_count,
                }
            )
        return summaries

    def compact_checkpoints(
        self,
        session_id: str | None = None,
        keep_last_n: int | None = None,
        vacuum: bool = False,
    ) -> int:
        """Prunes intermediate checkpoint rows, preserving turn 1 and the latest N turns."""
        keep_n = max(
            1,
            settings.checkpoint_keep_last_n if keep_last_n is None else keep_last_n,
        )
        deleted = 0

        with self._connect() as conn:
            if session_id:
                session_ids = [session_id]
            else:
                rows = conn.fetchall("SELECT DISTINCT session_id FROM interview_checkpoints")
                session_ids = [row[0] for row in rows]

            for sid in session_ids:
                turn_rows = conn.fetchall(
                    """
                    SELECT turn_count FROM interview_checkpoints
                    WHERE session_id = ?
                    ORDER BY turn_count ASC
                    """,
                    (sid,),
                )
                turns = [row[0] for row in turn_rows]
                if len(turns) <= keep_n + 1:
                    continue

                keep_turns = {turns[0], *turns[-keep_n:]}
                prune_turns = [t for t in turns if t not in keep_turns]
                for t in prune_turns:
                    deleted += conn.execute_rowcount(
                        "DELETE FROM interview_checkpoints WHERE session_id = ? AND turn_count = ?",
                        (sid, t),
                    )

            conn.commit()
            if vacuum and deleted > 0 and self.backend == "sqlite":
                conn.execute_rowcount("VACUUM")

        return deleted

    def delete_session(self, session_id: str) -> dict[str, int]:
        """Permanently purges all checkpoint, active-session, and idempotency rows (EC-020)."""
        with self._connect() as conn:
            deleted_checkpoints = conn.execute_rowcount(
                "DELETE FROM interview_checkpoints WHERE session_id = ?", (session_id,)
            )
            deleted_active = conn.execute_rowcount(
                "DELETE FROM interview_active_sessions WHERE session_id = ?", (session_id,)
            )
            deleted_idempotency = conn.execute_rowcount(
                "DELETE FROM interview_idempotency WHERE session_id = ?", (session_id,)
            )
            conn.commit()
            return {
                "deleted_checkpoints": deleted_checkpoints,
                "deleted_active_sessions": deleted_active,
                "deleted_idempotency": deleted_idempotency,
            }


checkpointer = InterviewCheckpointer()
