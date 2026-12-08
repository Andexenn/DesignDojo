"""Service managing interview session lifecycle, checkpointer, and LangGraph turn processing."""

from __future__ import annotations

import asyncio
import threading
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import TYPE_CHECKING, Any, cast

from fastapi import HTTPException

from designdojo.config import settings
from designdojo.constants.interview import make_speaking_turns
from designdojo.core.credentials import RequestCredentials, scoped_request_credentials
from designdojo.core.session_access import SessionOwner
from designdojo.graph.builder import process_turn
from designdojo.graph.checkpointer import InterviewCheckpointer, SessionConcurrencyError
from designdojo.graph.suggestions import suggest_replies
from designdojo.loaders.demo_sessions import load_demo_state
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.loaders.session_sampler import session_sampler
from designdojo.models.state import (
    AgentId,
    ChatMessage,
    InterviewState,
    StartInterviewResponse,
    TurnRequest,
    TurnResponse,
)
from designdojo.schemas.observability import (
    InterviewSessionResponse,
    SessionListResponse,
    SessionMetadataResponse,
    SessionSummaryItem,
)

if TYPE_CHECKING:
    from designdojo.observability.store import LocalTraceStore


class InterviewService:
    """Orchestrates interview sessions, checkpointer persistence, and LangGraph execution."""

    def __init__(
        self,
        checkpointer: InterviewCheckpointer,
        trace_store: LocalTraceStore | None = None,
    ) -> None:
        self.checkpointer = checkpointer
        self._trace_store = trace_store
        self._locks_guard = threading.Lock()
        self._session_locks: dict[str, tuple[threading.RLock, int]] = {}
        # One in-flight turn per session: a second request is rejected before any
        # LLM work rather than waiting in a queue (issue #22).
        self._turn_guard = threading.Lock()
        self._turns_in_flight: set[str] = set()
        # Reference-counted per-session asyncio.Locks keyed by (loop_id, session_id)
        # so abandoned sessions never leak memory and cross-loop tests stay isolated.
        self._async_locks: dict[tuple[int, str], tuple[asyncio.Lock, int]] = {}

    @contextmanager
    def _session_mutex(self, session_id: str) -> Iterator[None]:
        """Reference-counted per-session thread lock, evicted when nobody holds it."""
        with self._locks_guard:
            lock, refcount = self._session_locks.get(
                session_id, (threading.RLock(), 0)
            )
            self._session_locks[session_id] = (lock, refcount + 1)
        try:
            with lock:
                yield
        finally:
            with self._locks_guard:
                cur_lock, cur_count = self._session_locks.get(
                    session_id, (lock, 1)
                )
                if cur_count <= 1:
                    self._session_locks.pop(session_id, None)
                else:
                    self._session_locks[session_id] = (cur_lock, cur_count - 1)

    @staticmethod
    def _turn_busy_error() -> HTTPException:
        return HTTPException(
            status_code=409,
            detail=(
                "A turn is already running for this interview session. "
                "Wait for it to finish and retry."
            ),
            headers={"Retry-After": "1"},
        )

    @contextmanager
    def _turn_admission(self, session_id: str) -> Iterator[None]:
        """Claims the single turn slot for ``session_id`` or rejects immediately.

        The claim is taken before the per-session lock and before any LLM call, so a
        second tab cannot queue behind a long turn or double-spend tokens. ``finally``
        releases the slot on success, failure and caller cancellation.
        """
        with self._turn_guard:
            if session_id in self._turns_in_flight:
                raise self._turn_busy_error()
            self._turns_in_flight.add(session_id)
        try:
            yield
        finally:
            with self._turn_guard:
                self._turns_in_flight.discard(session_id)

    @asynccontextmanager
    async def _acquire_async_lock(
        self,
        session_id: str,
        *,
        reject_if_busy: bool = False,
    ) -> AsyncIterator[None]:
        """Reference-counted per-session asyncio.Lock with zero-leak eviction.

        ``reject_if_busy=True`` is the early admission path for turns: a busy lock
        raises 409 instead of waiting, so no worker thread is spawned.
        """
        key = (id(asyncio.get_running_loop()), session_id)
        lock, refcount = self._async_locks.get(key, (asyncio.Lock(), 0))
        if reject_if_busy and lock.locked():
            raise self._turn_busy_error()
        self._async_locks[key] = (lock, refcount + 1)
        try:
            async with lock:
                yield
        finally:
            cur_lock, cur_count = self._async_locks.get(key, (lock, 1))
            if cur_count <= 1:
                self._async_locks.pop(key, None)
            else:
                self._async_locks[key] = (cur_lock, cur_count - 1)

    def _recent_tuple_ids(
        self, owner: SessionOwner | None, problem_id: str | None
    ) -> list[str]:
        """Recently served tuple ids for this owner, so rotation can skip them.

        Best effort: a storage hiccup must never block starting a session.
        """
        if owner is None:
            return []
        try:
            session_ids = self.checkpointer.list_session_ids_for_owner(owner, limit=10)
            recent: list[str] = []
            for session_id in session_ids:
                state = self.checkpointer.get_latest_state(session_id)
                if state is None:
                    continue
                if problem_id and state.problem != problem_id:
                    continue
                tuple_id = (state.session_params or {}).get("tuple_id")
                if isinstance(tuple_id, str) and tuple_id:
                    recent.append(tuple_id)
            return recent
        except Exception:  # noqa: BLE001 - rotation is cosmetic, never fatal
            return []

    def start_interview(
        self,
        problem_id: str | None = "url-shortener",
        target_belt: str | None = None,
        demo_stage: str | None = None,
        owner: SessionOwner | None = None,
    ) -> StartInterviewResponse:
        """Initializes a parameterized interview session and checkpoints opening state."""
        demo_template: dict[str, Any] | None = None
        session_id = str(uuid.uuid4())
        try:
            sampled = session_sampler.sample_session(
                problem_id=problem_id,
                target_belt=target_belt,
                recent_tuples=self._recent_tuple_ids(owner, problem_id),
                seed=session_id,
            )
            if demo_stage is not None:
                demo_template = load_demo_state(demo_stage)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

        chosen_id = sampled.problem_id
        problem_data = sampled.problem_data
        opening_q = problem_data.get("prompt", "Design a scalable system for this problem.")
        prob_title = problem_data.get("title", chosen_id)
        opening_msg = (
            f"Welcome to the Dojo. Today's challenge: **{prob_title}**.\n\n"
            f"**Prompt:** {opening_q}\n\n"
            f"The Requirements Analyst bows: Take it from here. "
            f"What clarifying questions do you have about the scope, scale, or constraints "
            f"before we consider architecture?"
        )

        initial_context_est = max(1, round(len(opening_msg) / 4))
        active_provider = settings.resolve_provider()

        if demo_template is not None and demo_stage is not None:
            demo_note = (
                f"DEMO SESSION — seeded at the '{demo_stage}' fixture. "
                f"Not a real candidate run."
            )
            demo_context_est = max(1, round(len(demo_note) / 4))
            initial_state = InterviewState.model_validate(demo_template)
            initial_state.problem = chosen_id
            initial_state.target_belt = sampled.target_belt
            initial_state.session_belt_floor = sampled.floor_belt
            initial_state.session_belt_ceiling = sampled.ceiling_belt
            initial_state.difficulty_score = sampled.difficulty_report.score
            initial_state.canonical_survives = sampled.difficulty_report.canonical_survives
            initial_state.session_params = sampled.params
            initial_state.difficulty_breakdown = sampled.difficulty_report.breakdown
            initial_state.demo_stage = demo_stage
            initial_state.messages.append(
                ChatMessage(role="system", sender="system", content=demo_note)
            )
            initial_state.route = {
                "turn_metrics": {
                    "duration_ms": 0.0,
                    "llm_latency_ms": 0.0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "context_tokens": demo_context_est,
                    "context_estimated": True,
                    "tokens_per_sec": 0.0,
                    "session_tokens_used": 0,
                    "max_session_tokens": max(1000, int(settings.max_session_tokens)),
                    "context_messages": 1,
                    "total_messages": 1,
                    "compaction_count": 0,
                    "model": settings.get_provider_model(active_provider),
                    "jev_invoked": False,
                    "jev_latency_ms": 0.0,
                }
            }
            response_message = demo_note
        else:
            initial_state = InterviewState(
                problem=chosen_id,
                stage="CLARIFYING",
                turnCount=1,
                lastSpeaker="analyst",
                target_belt=sampled.target_belt,
                session_belt_floor=sampled.floor_belt,
                session_belt_ceiling=sampled.ceiling_belt,
                difficulty_score=sampled.difficulty_report.score,
                canonical_survives=sampled.difficulty_report.canonical_survives,
                session_params=sampled.params,
                difficulty_breakdown=sampled.difficulty_report.breakdown,
                speakingTurns=make_speaking_turns("analyst"),
                messages=[
                    ChatMessage(
                        role="assistant",
                        sender="analyst",
                        content=opening_msg,
                    )
                ],
                route={
                    "turn_metrics": {
                        "duration_ms": 0.0,
                        "llm_latency_ms": 0.0,
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                        "context_tokens": initial_context_est,
                        "context_estimated": True,
                        "tokens_per_sec": 0.0,
                        "session_tokens_used": 0,
                        "max_session_tokens": max(1000, int(settings.max_session_tokens)),
                        "context_messages": 1,
                        "total_messages": 1,
                        "compaction_count": 0,
                        "model": settings.get_provider_model(active_provider),
                        "jev_invoked": False,
                        "jev_latency_ms": 0.0,
                    }
                },
            )
            response_message = opening_msg

        initial_state.route = {
            **(initial_state.route or {}),
            "suggested_replies": suggest_replies(initial_state, response_message),
        }
        self.checkpointer.save_state(session_id, initial_state, owner=owner)

        return StartInterviewResponse(
            session_id=session_id,
            message=response_message,
            state=initial_state,
        )

    def is_demo_session(self, session_id: str) -> bool:
        """True when the latest checkpoint was seeded from a demo fixture stage."""
        state = self.checkpointer.get_latest_state(session_id)
        return bool(state is not None and state.demo_stage is not None)

    def submit_turn(
        self,
        payload: TurnRequest,
        *,
        credentials: RequestCredentials | None = None,
        progress: Callable[..., None] | None = None,
    ) -> TurnResponse:
        """Processes an interview turn under a per-session lock with optional idempotency."""
        with (
            self._turn_admission(payload.session_id),
            self._session_mutex(payload.session_id),
            scoped_request_credentials(credentials),
        ):
            if payload.client_turn_id:
                cached = self.checkpointer.get_idempotent_turn(
                    payload.session_id, payload.client_turn_id
                )
                if cached is not None:
                    cached_state = self.checkpointer.get_state_at_turn(
                        payload.session_id, cached["turn_count"]
                    ) or self.checkpointer.get_latest_state(payload.session_id)
                    if cached_state is not None:
                        return TurnResponse(
                            session_id=payload.session_id,
                            speaker=cast(AgentId, cached["speaker"]),
                            response=cached["response_text"],
                            state=cached_state,
                        )

            current_state = self.checkpointer.get_latest_state(payload.session_id)
            if not current_state:
                raise HTTPException(
                    status_code=404,
                    detail=f"Interview session '{payload.session_id}' not found.",
                )

            if payload.regenerate_turn is not None:
                return self._regenerate_turn(payload, current_state)

            speaker, response_text, updated_state = process_turn(
                state=current_state,
                user_message=payload.user_message,
                whiteboard=payload.whiteboard,
                session_id=payload.session_id,
                action=payload.action,
                attachments=payload.attachments,
                progress=progress,
            )

            try:
                self.checkpointer.save_state(
                    payload.session_id,
                    updated_state,
                    expected_turn=current_state.turnCount,
                )
            except SessionConcurrencyError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc

            if payload.client_turn_id:
                self.checkpointer.save_idempotent_turn(
                    session_id=payload.session_id,
                    client_turn_id=payload.client_turn_id,
                    turn_count=updated_state.turnCount,
                    speaker=speaker,
                    response_text=response_text,
                )

            return TurnResponse(
                session_id=payload.session_id,
                speaker=speaker,
                response=response_text,
                state=updated_state,
            )

    def _regenerate_turn(
        self,
        payload: TurnRequest,
        current_state: InterviewState,
    ) -> TurnResponse:
        """Re-runs the latest turn from its pre-turn checkpoint, replacing its result.

        Idempotency: the generic check at the top of :meth:`submit_turn` returns the
        cached response when the regeneration request is retried with the same
        ``client_turn_id``. A successful replacement also rewrites cached responses
        for the original turn so a late retry of the first answer cannot resurrect it.
        """
        target = int(payload.regenerate_turn or 0)
        if target != current_state.turnCount:
            raise HTTPException(
                status_code=409,
                detail="Only the most recent turn can be regenerated.",
            )

        base_state = self.checkpointer.get_state_at_turn(payload.session_id, target - 1)
        if base_state is None:
            raise HTTPException(
                status_code=409,
                detail="The checkpoint before this turn is no longer available.",
            )
        original_state = self.checkpointer.get_state_at_turn(payload.session_id, target)
        if original_state is None:
            raise HTTPException(
                status_code=409,
                detail="This turn has no stored checkpoint to regenerate.",
            )

        user_message = ""
        candidate_index = len(base_state.messages)
        if candidate_index < len(original_state.messages):
            candidate = original_state.messages[candidate_index]
            if candidate.sender == "candidate":
                user_message = (candidate.original_content or candidate.content).strip()
        if not user_message:
            raise HTTPException(
                status_code=409,
                detail="This turn has no candidate message to regenerate.",
            )

        speaker, response_text, updated_state = process_turn(
            state=base_state,
            user_message=user_message,
            whiteboard=payload.whiteboard,
            session_id=payload.session_id,
            action="chat",
        )

        try:
            self.checkpointer.save_state(
                payload.session_id,
                updated_state,
                expected_turn=target,
            )
        except SessionConcurrencyError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        self.checkpointer.update_idempotent_responses_for_turn(
            payload.session_id,
            target,
            speaker=speaker,
            response_text=response_text,
        )
        if payload.client_turn_id:
            self.checkpointer.save_idempotent_turn(
                session_id=payload.session_id,
                client_turn_id=payload.client_turn_id,
                turn_count=updated_state.turnCount,
                speaker=speaker,
                response_text=response_text,
            )

        return TurnResponse(
            session_id=payload.session_id,
            speaker=speaker,
            response=response_text,
            state=updated_state,
        )

    def rewind_session(
        self,
        session_id: str,
        turn_count: int,
    ) -> InterviewSessionResponse:
        """Restores the checkpoint before ``turn_count`` and disowns later turns.

        The candidate can then answer ``turn_count`` again; the new answer continues
        the branch from the restored state. Later checkpoints, cached turn responses
        and traces are deleted so the abandoned branch can never leak back in.
        """
        with self._turn_admission(session_id), self._session_mutex(session_id):
            current_state = self.checkpointer.get_latest_state(session_id)
            if current_state is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Interview session '{session_id}' not found.",
                )
            if turn_count < 2:
                raise HTTPException(
                    status_code=400,
                    detail="Rewind target must be a candidate turn (turn 2 or later).",
                )
            if turn_count == current_state.turnCount + 1:
                # A retried rewind lands exactly on the branch tip; returning the
                # current state keeps the endpoint idempotent instead of failing.
                return InterviewSessionResponse(
                    session_id=session_id,
                    state=current_state,
                    checkpoints=self.checkpointer.list_checkpoints(session_id),
                )
            if turn_count > current_state.turnCount:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Cannot rewind to turn {turn_count}: the session is at turn "
                        f"{current_state.turnCount}."
                    ),
                )

            base_state = self.checkpointer.get_state_at_turn(
                session_id, turn_count - 1
            )
            if base_state is None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"The checkpoint before turn {turn_count} is no longer available."
                    ),
                )

            self.checkpointer.rewind_to_turn(session_id, turn_count - 1)
            self._resolve_trace_store().clear_traces_after_turn(
                session_id, turn_count - 1
            )

            return InterviewSessionResponse(
                session_id=session_id,
                state=base_state,
                checkpoints=self.checkpointer.list_checkpoints(session_id),
            )

    def get_interview_session(self, session_id: str) -> InterviewSessionResponse:
        """Retrieves session state and history checkpoints for resumption."""
        current_state = self.checkpointer.get_latest_state(session_id)
        if not current_state:
            raise HTTPException(
                status_code=404,
                detail=f"Interview session '{session_id}' not found.",
            )

        checkpoints = self.checkpointer.list_checkpoints(session_id)
        return InterviewSessionResponse(
            session_id=session_id,
            state=current_state,
            checkpoints=checkpoints,
        )

    def list_sessions(
        self,
        *,
        session_ids: list[str] | None = None,
        owner: SessionOwner | None = None,
        limit: int = 50,
    ) -> SessionListResponse:
        """Returns lightweight summaries for recent, caller-owned interview sessions."""
        rows = self.checkpointer.list_sessions(
            session_ids=session_ids,
            owner=owner,
            limit=limit,
        )
        for row in rows:
            # `problem_id` is the kata slug; add the human title so a second
            # device can render the sidebar before the catalog request lands.
            row["kata"] = row["problem_id"]
            row["title"] = row.pop("display_title", None) or self._problem_title(
                row["problem_id"]
            )
        return SessionListResponse(
            sessions=[SessionSummaryItem.model_validate(item) for item in rows]
        )

    def update_session_metadata(
        self,
        session_id: str,
        *,
        set_title: bool = False,
        title: str | None = None,
        pinned: bool | None = None,
    ) -> SessionMetadataResponse:
        """Renames or pins one session; returns the resolved title for the sidebar."""
        if not set_title and pinned is None:
            raise HTTPException(
                status_code=400,
                detail="Provide a new title or a pinned value.",
            )

        clean_title = (title or "").strip() if set_title else None
        updated = self.checkpointer.update_session_metadata(
            session_id,
            display_title=clean_title or None,
            reset_title=set_title and not clean_title,
            pinned=pinned,
        )
        if updated == 0:
            raise HTTPException(
                status_code=404,
                detail=f"Interview session '{session_id}' not found.",
            )

        # Reuse the list projection so a custom title and the kata fallback resolve
        # exactly the way the sidebar will see them on the next refresh.
        summaries = self.checkpointer.list_sessions(session_ids=[session_id], limit=1)
        summary = summaries[0] if summaries else None
        if summary is None:
            raise HTTPException(
                status_code=404,
                detail=f"Interview session '{session_id}' not found.",
            )
        resolved_title = summary.get("display_title") or self._problem_title(
            str(summary["problem_id"])
        )
        return SessionMetadataResponse(
            session_id=session_id,
            title=str(resolved_title),
            pinned=bool(summary["pinned"]),
        )

    @staticmethod
    def _problem_title(problem_id: str) -> str:
        try:
            data = ProblemLoader.load_problem(problem_id)
            return str(data.get("title") or problem_id)
        except Exception:
            return problem_id.replace("-", " ").replace("_", " ").title()

    def compact_session_memory(
        self,
        session_id: str,
        keep_recent_messages: int | None = None,
        keep_recent_tools: int | None = None,
        prune_checkpoints: bool = False,
        keep_last_checkpoints: int | None = None,
    ) -> dict[str, object]:
        """Runs refetchable tool-output clearing and rolling conversation compaction."""
        from designdojo.graph.workers.memory_compactor import memory_worker

        state = self.checkpointer.get_latest_state(session_id)
        if not state:
            raise HTTPException(
                status_code=404,
                detail=f"Interview session '{session_id}' not found.",
            )

        cleared_now = memory_worker.clear_stale_tool_outputs(
            state,
            keep_recent_tools=keep_recent_tools,
            force=True,
        )
        compacted = memory_worker.compact_messages(
            state,
            keep_recent_messages=keep_recent_messages,
            force=True,
        )
        self.checkpointer.save_state(session_id, state)

        pruned_rows = 0
        if prune_checkpoints:
            pruned_rows = self.checkpointer.compact_checkpoints(
                session_id=session_id,
                keep_last_n=keep_last_checkpoints,
            )

        return {
            "session_id": session_id,
            "cleared_tool_outputs_now": cleared_now,
            "total_cleared_tool_outputs": state.memory.cleared_tool_outputs,
            "compacted": compacted,
            "compaction_count": state.memory.compaction_count,
            "compacted_up_to_index": state.memory.compacted_up_to_index,
            "total_messages_preserved": len(state.messages),
            "pruned_checkpoints": pruned_rows,
            "summary": state.memory.summary,
        }

    def _resolve_trace_store(self) -> LocalTraceStore:
        """Returns the injected trace store, or the process-wide one outside tests."""
        if self._trace_store is not None:
            return self._trace_store
        from designdojo.observability.store import trace_store

        return trace_store

    def delete_session(self, session_id: str) -> dict[str, object]:
        """Deletes all local checkpoints and observability traces for a session (EC-020)."""
        with self._session_mutex(session_id):
            cp_counts = self.checkpointer.delete_session(session_id)
            deleted_traces = self._resolve_trace_store().clear_traces(session_id=session_id)

        total_deleted = (
            cp_counts["deleted_checkpoints"]
            + cp_counts["deleted_active_sessions"]
            + deleted_traces
        )
        if total_deleted == 0:
            raise HTTPException(
                status_code=404,
                detail=f"Interview session '{session_id}' not found.",
            )

        return {
            "session_id": session_id,
            "deleted_checkpoints": cp_counts["deleted_checkpoints"],
            "deleted_idempotency": cp_counts["deleted_idempotency"],
            "deleted_traces": deleted_traces,
            "status": "deleted",
        }

    # ------------------------------------------------------------------
    # Non-Blocking Async API Entrypoints (Safe on Single-Worker Event Loop)
    # ------------------------------------------------------------------
    async def astart_interview(
        self,
        problem_id: str | None = "url-shortener",
        target_belt: str | None = None,
        demo_stage: str | None = None,
        owner: SessionOwner | None = None,
    ) -> StartInterviewResponse:
        """Non-blocking async wrapper for session initialization."""
        return await asyncio.to_thread(
            self.start_interview, problem_id, target_belt, demo_stage, owner
        )

    async def asubmit_turn(
        self,
        payload: TurnRequest,
        *,
        credentials: RequestCredentials | None = None,
        progress: Callable[..., None] | None = None,
    ) -> TurnResponse:
        """Processes an interview turn off the event loop under an async per-session lock."""
        async with self._acquire_async_lock(
            payload.session_id, reject_if_busy=True
        ):
            return await asyncio.to_thread(
                self.submit_turn, payload, credentials=credentials, progress=progress
            )

    async def aget_interview_session(self, session_id: str) -> InterviewSessionResponse:
        """Non-blocking async wrapper for checkpoint retrieval."""
        return await asyncio.to_thread(self.get_interview_session, session_id)

    async def arewind_session(
        self, session_id: str, turn_count: int
    ) -> InterviewSessionResponse:
        """Non-blocking async wrapper for rewinding to a candidate turn."""
        async with self._acquire_async_lock(session_id, reject_if_busy=True):
            return await asyncio.to_thread(
                self.rewind_session, session_id, turn_count
            )

    async def alist_sessions(
        self,
        *,
        session_ids: list[str] | None = None,
        owner: SessionOwner | None = None,
        limit: int = 50,
    ) -> SessionListResponse:
        """Non-blocking async wrapper for session summary listing."""
        return await asyncio.to_thread(
            self.list_sessions,
            session_ids=session_ids,
            owner=owner,
            limit=limit,
        )

    async def aupdate_session_metadata(
        self,
        session_id: str,
        *,
        set_title: bool = False,
        title: str | None = None,
        pinned: bool | None = None,
    ) -> SessionMetadataResponse:
        """Non-blocking async wrapper for renaming and pinning a session."""
        return await asyncio.to_thread(
            self.update_session_metadata,
            session_id,
            set_title=set_title,
            title=title,
            pinned=pinned,
        )

    async def acompact_session_memory(
        self,
        session_id: str,
        keep_recent_messages: int | None = None,
        keep_recent_tools: int | None = None,
        prune_checkpoints: bool = False,
        keep_last_checkpoints: int | None = None,
    ) -> dict[str, object]:
        """Non-blocking async wrapper for session compaction."""
        async with self._acquire_async_lock(session_id):
            return await asyncio.to_thread(
                self.compact_session_memory,
                session_id,
                keep_recent_messages,
                keep_recent_tools,
                prune_checkpoints,
                keep_last_checkpoints,
            )

    async def adelete_session(self, session_id: str) -> dict[str, object]:
        """Non-blocking async wrapper for session purge (EC-020)."""
        async with self._acquire_async_lock(session_id):
            return await asyncio.to_thread(self.delete_session, session_id)
