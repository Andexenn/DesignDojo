from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from designdojo.config import settings
from designdojo.models.state import InterviewState


class InterviewCheckpointer:
    def __init__(self, db_path: str | None = None):
        self.db_path = Path(db_path or settings.checkpoint_db_path)
        self._init_db()

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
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
            conn.commit()

    def save_state(self, session_id: str, state: InterviewState) -> None:
        now = datetime.now(UTC).isoformat()
        state_dict = state.model_dump()
        state_json = json.dumps(state_dict)

        with sqlite3.connect(self.db_path) as conn:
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

    def get_latest_state(self, session_id: str) -> InterviewState | None:
        with sqlite3.connect(self.db_path) as conn:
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
        with sqlite3.connect(self.db_path) as conn:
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


checkpointer = InterviewCheckpointer()
