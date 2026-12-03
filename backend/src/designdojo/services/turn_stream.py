"""Server-Sent Events framing and the turn-streaming generator (issue #10, Part II).

The panel's LLM client is non-streaming, so ``token`` frames are produced by
chunking the *already OutputGuard-cleared* reply into word-level deltas. This is
post-guard chunking by design (see ``docs/benchmarks/QA_AUDIT_AND_SSE_ASYNC_PLAN.md``
Part II §2): no prompt-leak text can reach the browser before the guard clears it.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from typing import Any

from fastapi import Request

from designdojo.core.credentials import RequestCredentials
from designdojo.models.state import TurnRequest, TurnResponse
from designdojo.services.interview_service import InterviewService

KEEPALIVE_SECONDS = 15.0

# Split into word + trailing whitespace runs so concatenating deltas reproduces
# the original reply byte-for-byte (including any leading whitespace run).
_CHUNK_RE = re.compile(r"\S+\s*|\s+")


def format_sse(event: str, data: dict[str, Any]) -> str:
    """Formats one strict WHATWG SSE frame with a single-line JSON payload."""
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def chunk_reply(text: str) -> list[str]:
    """Word-level deltas that preserve all whitespace when concatenated."""
    return _CHUNK_RE.findall(text)


async def stream_turn_events(
    *,
    service: InterviewService,
    payload: TurnRequest,
    credentials: RequestCredentials | None,
    request: Request,
    keepalive_seconds: float = KEEPALIVE_SECONDS,
) -> AsyncIterator[str]:
    """Yields SSE frames while the turn pipeline runs in a producer task."""
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def produce() -> None:
        try:
            await queue.put(
                format_sse(
                    "agent_status",
                    {"step": "analyzing", "detail": "Reading your answer and the whiteboard..."},
                )
            )
            await queue.put(
                format_sse(
                    "agent_status",
                    {"step": "routing", "detail": "Deciding which specialist should reply..."},
                )
            )

            response: TurnResponse = await service.asubmit_turn(
                payload, credentials=credentials
            )

            await queue.put(
                format_sse(
                    "agent_status",
                    {"step": "speaking", "speaker": response.speaker},
                )
            )
            for delta in chunk_reply(response.response):
                await queue.put(format_sse("token", {"delta": delta}))
            await queue.put(
                format_sse("done", response.model_dump(mode="json"))
            )
        except Exception as exc:  # Never surface a 500 mid-stream.
            await queue.put(format_sse("error", {"message": str(exc)}))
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
