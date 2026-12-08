from __future__ import annotations

import logging
import time
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from designdojo.core.sanitizer import redact_secrets, redact_secrets_in_obj
from designdojo.observability.models import Span, SpanEvent, Trace
from designdojo.observability.store import trace_store

logger = logging.getLogger("designdojo.tracer")

# The trace store keeps `TRACES_KEEP_LAST_N` rows (default 200). Pruning every write
# would add a table scan to every turn, so amortise it: the startup prune handles
# restarts and every N finished traces keeps a long-running process bounded.
PRUNE_EVERY_WRITES = 50
_writes_since_prune = 0


def _prune_after_write() -> None:
    """Prunes old traces once every ``PRUNE_EVERY_WRITES`` persisted traces."""
    global _writes_since_prune
    _writes_since_prune += 1
    if _writes_since_prune < PRUNE_EVERY_WRITES:
        return
    _writes_since_prune = 0
    try:
        trace_store.prune_old_traces()
    except Exception as exc:  # noqa: BLE001 - retention must never break a turn
        logger.warning("Trace prune failed (continuing): %s", exc)


class ActiveSpan:
    """Wrapper around a Span for active mutation during context management."""

    def __init__(self, span: Span) -> None:
        self.span = span
        self._start_perf = time.perf_counter()

    def set_attribute(self, key: str, value: Any) -> None:
        self.span.attributes[key] = redact_secrets_in_obj(value)

    def set_attributes(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            self.span.attributes[k] = redact_secrets_in_obj(v)

    def add_event(self, name: str, attributes: dict[str, Any] | None = None) -> None:
        self.span.events.append(
            SpanEvent(name=name, attributes=redact_secrets_in_obj(attributes or {}))
        )

    def record_error(self, err: str | Exception) -> None:
        clean_err = redact_secrets(err)
        self.span.status = "ERROR"
        self.span.error_message = clean_err
        self.add_event("exception", {"error": clean_err})

    def close(self) -> None:
        self.span.end_time = datetime.now(UTC).isoformat()
        elapsed_sec = time.perf_counter() - self._start_perf
        self.span.duration_ms = round(elapsed_sec * 1000, 2)


class ActiveTrace:
    """Manager for a single interview turn trace and its hierarchical spans."""

    def __init__(self, trace: Trace) -> None:
        self.trace = trace
        self._start_perf = time.perf_counter()
        self._active_span_stack: list[ActiveSpan] = []

    @contextmanager
    def span(self, name: str) -> Generator[ActiveSpan, None, None]:
        parent_id = self._active_span_stack[-1].span.span_id if self._active_span_stack else None
        raw_span = Span(
            trace_id=self.trace.trace_id,
            parent_span_id=parent_id,
            name=name,
        )
        active = ActiveSpan(raw_span)
        self._active_span_stack.append(active)

        try:
            yield active
        except Exception as exc:
            clean_exc = redact_secrets(exc)
            active.record_error(clean_exc)
            self.trace.status = "ERROR"
            self.trace.error_message = clean_exc
            raise
        finally:
            active.close()
            self._active_span_stack.pop()
            self.trace.spans.append(active.span)

    def set_summary(
        self,
        active_speaker: str | None = None,
        model: str | None = None,
        provider: str | None = None,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        response_preview: str | None = None,
    ) -> None:
        if active_speaker is not None:
            self.trace.active_speaker = active_speaker
        if model is not None:
            self.trace.model = model
        if provider is not None:
            self.trace.provider = provider
        if prompt_tokens is not None:
            self.trace.prompt_tokens += prompt_tokens
        if completion_tokens is not None:
            self.trace.completion_tokens += completion_tokens
        self.trace.total_tokens = self.trace.prompt_tokens + self.trace.completion_tokens
        if response_preview is not None:
            self.trace.response_preview = response_preview[:200]

    def elapsed_ms(self) -> float:
        """Milliseconds since this trace opened (used to size the tail span)."""
        return round((time.perf_counter() - self._start_perf) * 1000, 2)

    def record_span(
        self,
        name: str,
        *,
        parent_span_id: str | None = None,
        start_offset_ms: float = 0.0,
        duration_ms: float = 0.0,
        attributes: dict[str, Any] | None = None,
        base_iso: str | None = None,
    ) -> Span:
        """Records a span whose timing was measured outside the live span context.

        The turn pipeline measures each stage in ``meta['timings_ms']``; this turns
        those measurements into real waterfall entries without re-running the work.
        """
        base = datetime.fromisoformat(base_iso or self.trace.created_at)
        start = base + timedelta(milliseconds=max(0.0, start_offset_ms))
        end = start + timedelta(milliseconds=max(0.0, duration_ms))
        raw_span = Span(
            trace_id=self.trace.trace_id,
            parent_span_id=parent_span_id,
            name=name,
            start_time=start.isoformat(),
            end_time=end.isoformat(),
            duration_ms=round(max(0.0, duration_ms), 2),
        )
        if attributes:
            raw_span.attributes.update(redact_secrets_in_obj(attributes))
        self.trace.spans.append(raw_span)
        return raw_span

    def finish(self) -> Trace:
        elapsed_sec = time.perf_counter() - self._start_perf
        self.trace.duration_ms = round(elapsed_sec * 1000, 2)
        # Live spans close after the synthetic stage spans were recorded; sort so the
        # waterfall always starts with the parent `turn` span.
        self.trace.spans.sort(key=lambda span: span.start_time)
        trace_store.save_trace(self.trace)
        _prune_after_write()
        return self.trace


@contextmanager
def trace_turn(
    session_id: str,
    turn_number: int,
    stage: str,
    problem_id: str,
    user_message: str,
    demo_session: bool = False,
) -> Generator[ActiveTrace, None, None]:
    """Context manager for tracing an entire interview turn execution."""
    raw_trace = Trace(
        session_id=session_id,
        turn_number=turn_number,
        stage=stage,
        problem_id=problem_id,
        user_message=user_message,
        demo_session=demo_session,
    )
    active_trace = ActiveTrace(raw_trace)
    try:
        yield active_trace
    except Exception as exc:
        clean_exc = redact_secrets(exc)
        active_trace.trace.status = "ERROR"
        active_trace.trace.error_message = clean_exc
        raise
    finally:
        active_trace.finish()
