"""Server-Sent Events framing and the turn-streaming generator (issue #10, Part II).

The panel's LLM client is non-streaming, so ``token`` frames are produced by
chunking the *already OutputGuard-cleared* reply into word-level deltas. This is
post-guard chunking by design (see ``docs/architecture/API_AND_STREAMING.md``):
no prompt-leak text can reach the browser before the guard clears it.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from typing import Any

from fastapi import HTTPException, Request

from designdojo.config import settings
from designdojo.core.credentials import RequestCredentials
from designdojo.core.rate_limiter import free_tier_rate_limiter
from designdojo.models.state import TurnRequest, TurnResponse
from designdojo.services.interview_service import InterviewService

KEEPALIVE_SECONDS = 15.0


class SseEvent:
    """Event names shared with the browser client (``frontend/src/lib/sse.ts``)."""

    AGENT_STATUS = "agent_status"
    TOKEN = "token"
    DONE = "done"
    ERROR = "error"


# Split into word + trailing whitespace runs so concatenating deltas reproduces
# the original reply byte-for-byte (including any leading whitespace run).
_CHUNK_RE = re.compile(r"\S+\s*|\s+")


def format_sse(event: str, data: dict[str, Any]) -> str:
    """Formats one strict WHATWG SSE frame with a single-line JSON payload."""
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def chunk_reply(text: str, *, words_per_chunk: int = 4) -> list[str]:
    """Word-level deltas that preserve all whitespace when concatenated.

    Chunks a few words at a time: one frame per word caused a re-render storm in the
    browser and visible jitter. Concatenating the chunks still reproduces ``text``.
    """
    tokens = _CHUNK_RE.findall(text)
    if not tokens:
        return []
    size = max(1, int(words_per_chunk))
    return ["".join(tokens[i : i + size]) for i in range(0, len(tokens), size)]


async def stream_turn_events(
    *,
    service: InterviewService,
    payload: TurnRequest,
    credentials: RequestCredentials | None,
    request: Request,
    keepalive_seconds: float = KEEPALIVE_SECONDS,
    quota_remaining: int | None = None,
    usage_subject: str | None = None,
) -> AsyncIterator[str]:
    """Yields SSE frames while the turn pipeline runs in a producer task."""
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    loop = asyncio.get_running_loop()

    def progress(step: str, detail: str, speaker: str | None = None) -> None:
        """Thread-safe bridge from the turn worker into this SSE queue."""
        payload: dict[str, Any] = {"step": step, "detail": detail}
        if speaker:
            payload["speaker"] = speaker
        loop.call_soon_threadsafe(
            queue.put_nowait,
            format_sse(SseEvent.AGENT_STATUS, payload),
        )

    async def produce() -> None:
        try:
            await queue.put(
                format_sse(
                    SseEvent.AGENT_STATUS,
                    {"step": "analyzing", "detail": "Reading your answer and the whiteboard..."},
                )
            )

            response: TurnResponse = await service.asubmit_turn(
                payload,
                credentials=credentials,
                progress=progress,
            )

            await queue.put(
                format_sse(
                    SseEvent.AGENT_STATUS,
                    {"step": "speaking", "speaker": response.speaker},
                )
            )
            delay_s = max(0.0, float(settings.stream_chunk_delay_ms)) / 1000.0
            for delta in chunk_reply(response.response):
                await queue.put(format_sse(SseEvent.TOKEN, {"delta": delta}))
                if delay_s:
                    await asyncio.sleep(delay_s)

            turn_metrics = response.state.route.get("turn_metrics")
            if isinstance(turn_metrics, dict):
                token_usage: dict[str, Any] = dict(turn_metrics)
            else:
                token_usage = {}
            token_usage["session_tokens_used"] = response.state.sessionTokensUsed
            if usage_subject is not None:
                tokens = int(token_usage.get("total_tokens") or 0)
                if tokens > 0:
                    free_tier_rate_limiter.record(
                        bucket="tokens",
                        subject=usage_subject,
                        amount=tokens,
                    )

            done_payload: dict[str, Any] = response.model_dump(mode="json")
            done_payload.update(
                {
                    "turn_count": response.state.turnCount,
                    "stage": response.state.stage,
                    "token_usage": token_usage,
                    "quota_remaining": quota_remaining,
                }
            )
            await queue.put(format_sse(SseEvent.DONE, done_payload))
        except HTTPException as exc:
            error_payload: dict[str, Any] = {
                "message": exc.detail if isinstance(exc.detail, str) else str(exc.detail),
                "status": exc.status_code,
                "retryable": exc.status_code in (409, 429, 503),
            }
            if exc.headers:
                error_payload["headers"] = dict(exc.headers)
            await queue.put(format_sse(SseEvent.ERROR, error_payload))
        except Exception as exc:  # Never surface a 500 mid-stream.
            await queue.put(format_sse(SseEvent.ERROR, {"message": str(exc)}))
        finally:
            await queue.put(None)

    producer = asyncio.create_task(produce())

    yield "retry: 3000\n\n"

    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=keepalive_seconds)
            except TimeoutError:
                if await request.is_disconnected():
                    break
                yield ": keepalive\n\n"
                continue

            if item is None:
                break
            if await request.is_disconnected():
                # Stop emitting, but leave the producer running so the turn
                # checkpoint is still persisted atomically.
                break
            yield item
    finally:
        if producer.done():
            # Consume any exception so it never escapes the response.
            if not producer.cancelled():
                producer.exception()
        else:
            try:
                await asyncio.shield(producer)
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
