"""Lightweight per-IP sliding-window rate limiter for cloud Free Tier endpoints."""

from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import HTTPException, Request

_WINDOW_SECONDS = 3600.0


def extract_client_ip(request: Request) -> str:
    """Extracts client IP safely from reverse proxy headers or direct socket peer."""
    forwarded = (request.headers.get("x-forwarded-for") or "").strip()
    if forwarded:
        first = forwarded.split(",", 1)[0].strip()
        if first:
            return first
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class FreeTierRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter for hosted Free Tier traffic."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def reset(self) -> None:
        """Clears all rate-limit buckets (useful for isolated tests)."""
        with self._lock:
            self._buckets.clear()

    def check_and_record(
        self,
        *,
        bucket: str,
        client_ip: str,
        limit_per_hour: int,
    ) -> None:
        """Records a free-tier hit or raises HTTP 429 if the hourly IP budget is exhausted."""
        limit = max(1, int(limit_per_hour))
        now = time.monotonic()
        cutoff = now - _WINDOW_SECONDS
        key = (bucket, client_ip)

        with self._lock:
            hits = self._buckets.get(key)
            if hits is None:
                hits = deque()
                self._buckets[key] = hits

            while hits and hits[0] <= cutoff:
                hits.popleft()

            if len(hits) >= limit:
                retry_after = max(1, int(hits[0] + _WINDOW_SECONDS - now))
                raise HTTPException(
                    status_code=429,
                    detail=(
                        f"Free tier rate limit reached ({limit} {bucket}/hour per IP). "
                        "Open Settings -> Bring Your Own Key (or Connect with OpenRouter) "
                        "for unlimited turns with zero server key storage."
                    ),
                    headers={"Retry-After": str(retry_after)},
                )

            hits.append(now)

            # Evict stale empty buckets opportunistically to keep memory bounded
            if len(self._buckets) > 2048:
                stale_keys = [
                    k for k, q in self._buckets.items() if not q or q[-1] <= cutoff
                ]
                for sk in stale_keys:
                    self._buckets.pop(sk, None)

    def remaining(
        self,
        *,
        bucket: str,
        client_ip: str,
        limit_per_hour: int,
    ) -> int:
        """Returns the hourly budget left for this IP without recording a hit."""
        limit = max(1, int(limit_per_hour))
        cutoff = time.monotonic() - _WINDOW_SECONDS
        key = (bucket, client_ip)

        with self._lock:
            hits = self._buckets.get(key)
            if hits is None:
                return limit
            while hits and hits[0] <= cutoff:
                hits.popleft()
            return max(0, limit - len(hits))


free_tier_rate_limiter = FreeTierRateLimiter()
