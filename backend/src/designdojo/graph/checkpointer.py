from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from designdojo.config import settings
from designdojo.core.db import open_db_connection, resolve_persistence_backend
from designdojo.core.session_access import SessionOwner
from designdojo.models.state import InterviewState

_OWNERSHIP_COLUMNS = ("owner_user_id", "guest_id", "share_token_hash", "share_expires_at")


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
                    updated_at TEXT NOT NULL,
                    owner_user_id TEXT,
                    guest_id TEXT,
                    share_token_hash TEXT,
                    share_expires_at TEXT,
                    display_title TEXT,
                    pinned INTEGER NOT NULL DEFAULT 0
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
                    owner_user_id CHAR(36) NULL,
                    guest_id CHAR(36) NULL,
                    share_token_hash CHAR(64) NULL,
                    share_expires_at VARCHAR(64) NULL,
                    display_title VARCHAR(160) NULL,
                    pinned TINYINT NOT NULL DEFAULT 0,
                    PRIMARY KEY (session_id),
                    INDEX idx_sessions_guest (guest_id),
                    INDEX idx_sessions_owner_updated (owner_user_id, updated_at),
                    UNIQUE KEY uq_sessions_share_token (share_token_hash)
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
            if self.backend == "sqlite":
                self._ensure_sqlite_ownership_columns(conn)
                self._ensure_sqlite_session_metadata_columns(conn)
            conn.commit()

    @staticmethod
    def _ensure_sqlite_ownership_columns(conn) -> None:
        """Adds ownership columns to pre-#16 SQLite databases in place."""
        existing = {
            str(row[1])
            for row in conn.fetchall("PRAGMA table_info(interview_active_sessions)")
        }
        for column in _OWNERSHIP_COLUMNS:
            if column not in existing:
                conn.execute_rowcount(
                    f"ALTER TABLE interview_active_sessions ADD COLUMN {column} TEXT"
                )
        conn.execute_rowcount(
            "CREATE INDEX IF NOT EXISTS idx_sessions_guest "
            "ON interview_active_sessions(guest_id)"
        )
        conn.execute_rowcount(
            "CREATE INDEX IF NOT EXISTS idx_sessions_owner_updated "
            "ON interview_active_sessions(owner_user_id, updated_at)"
        )
        conn.execute_rowcount(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_sessions_share_token "
            "ON interview_active_sessions(share_token_hash)"
        )

    @staticmethod
    def _ensure_sqlite_session_metadata_columns(conn) -> None:
        """Adds rename/pin columns to pre-#36 SQLite databases in place."""
        existing = {
            str(row[1])
            for row in conn.fetchall("PRAGMA table_info(interview_active_sessions)")
        }
        if "display_title" not in existing:
            conn.execute_rowcount(
                "ALTER TABLE interview_active_sessions ADD COLUMN display_title TEXT"
            )
        if "pinned" not in existing:
            conn.execute_rowcount(
                "ALTER TABLE interview_active_sessions "
                "ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0"
            )

    def save_state(
        self,
        session_id: str,
        state: InterviewState,
        *,
        expected_turn: int | None = None,
        owner: SessionOwner | None = None,
    ) -> None:
        now = datetime.now(UTC).isoformat()
        state_dict = state.model_dump()
        state_json = json.dumps(state_dict)
        owner_user_id = owner.id if owner is not None and owner.kind == "user" else None
        guest_id = owner.id if owner is not None and owner.kind == "guest" else None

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
                    (session_id, problem, current_turn, current_stage, updated_at,
                     owner_user_id, guest_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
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
                    INSERT INTO interview_active_sessions
                    (session_id, problem, current_turn, current_stage, updated_at,
                     owner_user_id, guest_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET
                        problem = excluded.problem,
                        current_turn = excluded.current_turn,
                        current_stage = excluded.current_stage,
                        updated_at = excluded.updated_at
                """

            conn.execute_rowcount(
                cp_sql,
                (session_id, state.turnCount, state.stage, state_json, now),
            )
            conn.execute_rowcount(
                active_sql,
                (
                    session_id,
                    state.problem,
                    state.turnCount,
                    state.stage,
                    now,
                    owner_user_id,
                    guest_id,
                ),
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

    def update_idempotent_responses_for_turn(
        self,
        session_id: str,
        turn_count: int,
        *,
        speaker: str,
        response_text: str,
    ) -> int:
        """Keeps cached responses for a regenerated turn consistent with the new answer."""
        with self._connect() as conn:
            updated = conn.execute_rowcount(
                """
                UPDATE interview_idempotency
                SET speaker = ?, response_text = ?
                WHERE session_id = ? AND turn_count = ?
                """,
                (speaker, response_text, session_id, turn_count),
            )
            conn.commit()
        return updated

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

    def rewind_to_turn(self, session_id: str, keep_turn: int) -> dict[str, int]:
        """Discards checkpoints and cached turns after ``keep_turn`` and points the session there.

        Rewind is destructive on purpose: the abandoned branch must not be reachable
        through a later checkpoint or replayable through turn idempotency keys. The
        kept checkpoint is not rewritten, so its original ``created_at`` survives.
        """
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.begin_transaction()
            row = conn.fetchone(
                """
                SELECT stage FROM interview_checkpoints
                WHERE session_id = ? AND turn_count = ?
                LIMIT 1
                """,
                (session_id, keep_turn),
            )
            if row is None:
                conn.rollback()
                raise ValueError(f"Checkpoint {keep_turn} is not available.")
            deleted_checkpoints = conn.execute_rowcount(
                "DELETE FROM interview_checkpoints "
                "WHERE session_id = ? AND turn_count > ?",
                (session_id, keep_turn),
            )
            deleted_idempotency = conn.execute_rowcount(
                "DELETE FROM interview_idempotency "
                "WHERE session_id = ? AND turn_count > ?",
                (session_id, keep_turn),
            )
            conn.execute_rowcount(
                """
                UPDATE interview_active_sessions
                SET current_turn = ?, current_stage = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (keep_turn, str(row[0]), now, session_id),
            )
            conn.commit()
        return {
            "deleted_checkpoints": deleted_checkpoints,
            "deleted_idempotency": deleted_idempotency,
        }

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

    # ------------------------------------------------------------------
    # Session Ownership & Share Links (#16)
    # ------------------------------------------------------------------
    def get_session_ownership(self, session_id: str) -> dict[str, str | None] | None:
        """Returns the stored owner/share columns for a session, or None if it is missing."""
        columns = ", ".join(_OWNERSHIP_COLUMNS)
        with self._connect() as conn:
            row = conn.fetchone(
                f"SELECT {columns} FROM interview_active_sessions WHERE session_id = ?",
                (session_id,),
            )
        if row is None:
            return None
        return {
            name: (str(value) if value is not None else None)
            for name, value in zip(_OWNERSHIP_COLUMNS, row, strict=False)
        }

    def update_session_metadata(
        self,
        session_id: str,
        *,
        display_title: str | None = None,
        reset_title: bool = False,
        pinned: bool | None = None,
    ) -> int:
        """Updates the user-owned title and/or pin flag for one session (#36).

        Returns the number of rows changed. ``reset_title`` clears the custom title so
        the list falls back to the kata title.
        """
        assignments: list[str] = []
        params: list[Any] = []
        if reset_title:
            assignments.append("display_title = NULL")
        elif display_title is not None:
            assignments.append("display_title = ?")
            params.append(display_title)
        if pinned is not None:
            assignments.append("pinned = ?")
            params.append(1 if pinned else 0)
        if not assignments:
            raise ValueError("No session metadata fields to update.")
        params.append(session_id)

        with self._connect() as conn:
            updated = conn.execute_rowcount(
                "UPDATE interview_active_sessions "
                f"SET {', '.join(assignments)} WHERE session_id = ?",
                params,
            )
            conn.commit()
        return updated

    def list_session_ids_for_owner(
        self,
        owner: SessionOwner,
        *,
        limit: int = 500,
    ) -> list[str]:
        """Lists session ids owned by a user or guest, most recently updated first."""
        column = "owner_user_id" if owner.kind == "user" else "guest_id"
        eff_limit = max(1, min(int(limit), 1000))
        with self._connect() as conn:
            rows = conn.fetchall(
                f"""
                SELECT session_id FROM interview_active_sessions
                WHERE {column} = ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (owner.id, eff_limit),
            )
        return [str(row[0]) for row in rows]

    def get_session_id_by_share_token(
        self,
        token_hash: str,
        *,
        now: str | None = None,
    ) -> str | None:
        """Returns the session for an unexpired, unrevoked share token hash."""
        timestamp = now or datetime.now(UTC).isoformat()
        with self._connect() as conn:
            row = conn.fetchone(
                """
                SELECT session_id FROM interview_active_sessions
                WHERE share_token_hash = ?
                  AND share_expires_at IS NOT NULL
                  AND share_expires_at > ?
                LIMIT 1
                """,
                (token_hash, timestamp),
            )
        return str(row[0]) if row else None

    def set_session_share(
        self,
        session_id: str,
        *,
        token_hash: str,
        expires_at: str,
    ) -> int:
        """Stores (or replaces) the hashed share token for a session."""
        with self._connect() as conn:
            updated = conn.execute_rowcount(
                """
                UPDATE interview_active_sessions
                SET share_token_hash = ?, share_expires_at = ?
                WHERE session_id = ?
                """,
                (token_hash, expires_at, session_id),
            )
            conn.commit()
        return updated

    def clear_session_share(self, session_id: str) -> int:
        """Revokes the share link for a session."""
        with self._connect() as conn:
            updated = conn.execute_rowcount(
                """
                UPDATE interview_active_sessions
                SET share_token_hash = NULL, share_expires_at = NULL
                WHERE session_id = ?
                """,
                (session_id,),
            )
            conn.commit()
        return updated

    def claim_guest_sessions(self, *, user_id: str, guest_id: str) -> int:
        """Moves unowned guest sessions onto an account; idempotent and foreign-safe.

        Only rows still owned by this guest and not already owned by a user are touched,
        so a retry is a no-op and another user's session can never be adopted.
        """
        if not user_id or not guest_id:
            return 0
        with self._connect() as conn:
            updated = conn.execute_rowcount(
                """
                UPDATE interview_active_sessions
                SET owner_user_id = ?, guest_id = NULL
                WHERE guest_id = ? AND owner_user_id IS NULL
                """,
                (user_id, guest_id),
            )
            conn.commit()
        return updated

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
        owner: SessionOwner | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Lists active sessions, optionally scoped to an owner and/or specific IDs."""
        eff_limit = max(1, min(int(limit), 100))
        params: list[Any] = []
        conditions: list[str] = []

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
            conditions.append(f"a.session_id IN ({placeholders})")
            params.extend(clean_ids)

        if owner is not None:
            column = "owner_user_id" if owner.kind == "user" else "guest_id"
            conditions.append(f"a.{column} = ?")
            params.append(owner.id)

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        params.append(eff_limit)
        sql = f"""
            SELECT a.session_id, a.problem, a.current_turn, a.current_stage,
                   a.updated_at, a.display_title, a.pinned, c.state_json
            FROM interview_active_sessions AS a
            LEFT JOIN interview_checkpoints AS c
              ON c.session_id = a.session_id AND c.turn_count = a.current_turn
            {where_clause}
            ORDER BY a.pinned DESC, a.updated_at DESC
            LIMIT ?
        """

        with self._connect() as conn:
            rows = conn.fetchall(sql, params)

        summaries: list[dict[str, Any]] = []
        for (
            sid,
            problem,
            current_turn,
            current_stage,
            updated_at,
            display_title,
            pinned,
            raw_state,
        ) in rows:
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
                    "display_title": (
                        str(display_title) if display_title is not None else None
                    ),
                    "pinned": bool(pinned),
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
