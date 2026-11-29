from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from designdojo.config import settings
from designdojo.models.state import InterviewState


class SessionConcurrencyError(RuntimeError):
    """Raised when a concurrent turn write conflicts with the latest saved turn_count."""


class InterviewCheckpointer:
    def __init__(self, db_path: str | None = None):
        self.db_path = Path(db_path or settings.checkpoint_db_path)
        self._init_db()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        try:
            conn.execute("PRAGMA busy_timeout = 15000")
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS interview_checkpoints (
                    session_id TEXT NOT NULL,
                    turn_count INTEGER NOT NULL,
                    stage TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (session_id, turn_count)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS interview_active_sessions (
                    session_id TEXT PRIMARY KEY,
                    problem TEXT NOT NULL,
                    current_turn INTEGER NOT NULL,
                    current_stage TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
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
                """
            )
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
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT current_turn FROM interview_active_sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if row is not None and int(row[0]) != expected_turn:
                    conn.rollback()
                    raise SessionConcurrencyError(
                        f"Concurrent write on session '{session_id}': "
                        f"expected turn {expected_turn}, found {row[0]}."
                    )
            conn.execute(
                """
                INSERT OR REPLACE INTO interview_checkpoints
                (session_id, turn_count, stage, state_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, state.turnCount, state.stage, state_json, now),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO interview_active_sessions
                (session_id, problem, current_turn, current_stage, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, state.problem, state.turnCount, state.stage, now),
            )
            conn.commit()

    def get_state_at_turn(self, session_id: str, turn_count: int) -> InterviewState | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT state_json FROM interview_checkpoints
                WHERE session_id = ? AND turn_count = ?
                LIMIT 1
                """,
                (session_id, turn_count),
            ).fetchone()
            if not row:
                return None
            return InterviewState.model_validate(json.loads(row[0]))

    def get_idempotent_turn(
        self,
        session_id: str,
        client_turn_id: str,
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT turn_count, speaker, response_text FROM interview_idempotency
                WHERE session_id = ? AND client_turn_id = ?
                LIMIT 1
                """,
                (session_id, client_turn_id),
            ).fetchone()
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
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO interview_idempotency
                (session_id, client_turn_id, turn_count, speaker, response_text, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (session_id, client_turn_id, turn_count, speaker, response_text, now),
            )
            conn.commit()

    def get_latest_state(self, session_id: str) -> InterviewState | None:
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT state_json FROM interview_checkpoints
                WHERE session_id = ?
                ORDER BY turn_count DESC
                LIMIT 1
                """,
                (session_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            data = json.loads(row[0])
            return InterviewState.model_validate(data)

    def list_checkpoints(self, session_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT turn_count, stage, created_at FROM interview_checkpoints
                WHERE session_id = ?
                ORDER BY turn_count ASC
                """,
                (session_id,),
            )
            return [
                {"turn_count": row[0], "stage": row[1], "created_at": row[2]}
                for row in cursor.fetchall()
            ]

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
            cursor = conn.cursor()
            if session_id:
                session_ids = [session_id]
            else:
                cursor.execute("SELECT DISTINCT session_id FROM interview_checkpoints")
                session_ids = [row[0] for row in cursor.fetchall()]

            for sid in session_ids:
                cursor.execute(
                    """
                    SELECT turn_count FROM interview_checkpoints
                    WHERE session_id = ?
                    ORDER BY turn_count ASC
                    """,
                    (sid,),
                )
                turns = [row[0] for row in cursor.fetchall()]
                if len(turns) <= keep_n + 1:
                    continue

                keep_turns = {turns[0], *turns[-keep_n:]}
                prune_turns = [t for t in turns if t not in keep_turns]
                for t in prune_turns:
                    cursor.execute(
                        "DELETE FROM interview_checkpoints WHERE session_id = ? AND turn_count = ?",
                        (sid, t),
                    )
                    deleted += cursor.rowcount

            conn.commit()
            if vacuum and deleted > 0:
                conn.execute("VACUUM")

        return deleted

    def delete_session(self, session_id: str) -> dict[str, int]:
        """Permanently purges all checkpoint, active-session, and idempotency rows (EC-020)."""
        with self._connect() as conn:
            cur_cp = conn.execute(
                "DELETE FROM interview_checkpoints WHERE session_id = ?", (session_id,)
            )
            cur_act = conn.execute(
                "DELETE FROM interview_active_sessions WHERE session_id = ?", (session_id,)
            )
            cur_idem = conn.execute(
                "DELETE FROM interview_idempotency WHERE session_id = ?", (session_id,)
            )
            conn.commit()
            return {
                "deleted_checkpoints": cur_cp.rowcount,
                "deleted_active_sessions": cur_act.rowcount,
                "deleted_idempotency": cur_idem.rowcount,
            }


checkpointer = InterviewCheckpointer()
