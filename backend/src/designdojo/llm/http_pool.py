"""Shared synchronous and asynchronous HTTPX connection pools managed by app lifespan."""

from __future__ import annotations

import asyncio
import threading

import httpx

_POOL_LIMITS = httpx.Limits(
    max_connections=30,
    max_keepalive_connections=15,
    keepalive_expiry=30.0,
)

_sync_lock = threading.Lock()
_sync_client: httpx.Client | None = None
_async_client: httpx.AsyncClient | None = None
_async_loop_id: int | None = None


def get_sync_http_client() -> httpx.Client:
    """Returns a shared thread-safe synchronous httpx.Client for CLI/eval/threadpool callers."""
    global _sync_client
    if _sync_client is None or _sync_client.is_closed:
        with _sync_lock:
            if _sync_client is None or _sync_client.is_closed:
                # follow_redirects=False blocks 302-redirect SSRF pivots
                _sync_client = httpx.Client(limits=_POOL_LIMITS, follow_redirects=False)
    return _sync_client


def get_async_http_client() -> httpx.AsyncClient:
    """Returns a shared httpx.AsyncClient bound to the running asyncio event loop."""
    global _async_client, _async_loop_id
    try:
        loop_id: int | None = id(asyncio.get_running_loop())
    except RuntimeError:
        loop_id = None

    if _async_client is None or _async_client.is_closed or _async_loop_id != loop_id:
        _async_client = httpx.AsyncClient(limits=_POOL_LIMITS, follow_redirects=False)
        _async_loop_id = loop_id
    return _async_client


async def startup_http_pools() -> None:
    """Pre-initializes shared HTTP pools during FastAPI lifespan startup."""
    get_async_http_client()
    get_sync_http_client()


async def shutdown_http_pools() -> None:
    """Closes shared HTTP pools cleanly during FastAPI lifespan shutdown."""
    global _async_client, _async_loop_id, _sync_client
    if _async_client is not None and not _async_client.is_closed:
        await _async_client.aclose()
    _async_client = None
    _async_loop_id = None

    with _sync_lock:
        if _sync_client is not None and not _sync_client.is_closed:
            _sync_client.close()
        _sync_client = None
