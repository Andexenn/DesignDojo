"""Free Tier quota and rate limiting, backed by durable counters.

``UsageStore`` (``core/usage_store.py``) owns the SQLite/MySQL rows; this module
adds the request-facing helpers: client IP extraction and the subject key that
decides whose budget a request spends (signed-in user, or guest + IP).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from designdojo.core.usage_store import (
    PacerConfig,
    UsageBucket,
    UsageDecision,
    UsageSnapshot,
    UsageStore,
)
from fastapi import Request

if TYPE_CHECKING:
    from designdojo.core.session_access import SessionOwner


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


def usage_subject(identity: SessionOwner | None, request: Request) -> str:
    """Returns the durable quota key for a request.

    Signed-in users carry their allowance across devices and IPs as
    ``user:<id>``. Anonymous callers are charged ``guest:<ip>`` so rotating a
    guest token does not hand out a fresh budget.
    """
    if identity is not None and identity.kind == "user":
        return f"user:{identity.id}"
    return f"guest:{extract_client_ip(request)}"


def ip_subject(request: Request) -> str:
    """Quota key for endpoints that run before an account identity exists."""
    return f"ip:{extract_client_ip(request)}"


class FreeTierRateLimiter:
    """Durable per-subject quota guard for hosted Free Tier traffic."""

    def __init__(self, store: UsageStore | None = None) -> None:
        self.store = store or UsageStore()

    def reset(self) -> None:
        """Clears every counter (useful for isolated tests)."""
        self.store.reset()

    def check_and_record(
        self,
        *,
        bucket: UsageBucket,
        subject: str,
        limit_per_hour: int,
        amount: int = 1,
        token_limit_per_hour: int = 0,
        pacer: PacerConfig | None = None,
        global_pacer: PacerConfig | None = None,
    ) -> UsageDecision:
        """Records a hit or raises HTTP 429 when hourly quotas or GCRA pacers trip."""
        return self.store.check_and_record(
            bucket=bucket,
            subject=subject,
            limit_per_hour=limit_per_hour,
            amount=amount,
            token_limit_per_hour=token_limit_per_hour,
            pacer=pacer,
            global_pacer=global_pacer,
        )

    def check_and_pace(
        self,
        *,
        bucket: UsageBucket,
        subject: str,
        burst: int,
        interval_seconds: float,
        global_scope: bool = False,
    ) -> UsageDecision | None:
        """Applies durable GCRA pacing for ``(subject, bucket)``; returns None if disabled."""
        return self.store.check_and_pace(
            bucket=bucket,
            subject=subject,
            burst=burst,
            interval_seconds=interval_seconds,
            global_scope=global_scope,
        )

    def record(
        self,
        *,
        bucket: UsageBucket,
        subject: str,
        amount: int = 1,
    ) -> None:
        """Adds usage without enforcing a ceiling (token accounting)."""
        self.store.record(bucket=bucket, subject=subject, amount=amount)

    def check_limit(
        self,
        *,
        bucket: UsageBucket,
        subject: str,
        limit_per_hour: int,
    ) -> None:
        """Raises HTTP 429 when a budget is already spent, without recording."""
        self.store.check_limit(
            bucket=bucket,
            subject=subject,
            limit_per_hour=limit_per_hour,
        )

    def remaining(
        self,
        *,
        bucket: UsageBucket,
        subject: str,
        limit_per_hour: int,
    ) -> int:
        """Returns the hourly budget left for this subject."""
        return self.store.remaining(
            bucket=bucket,
            subject=subject,
            limit_per_hour=limit_per_hour,
        )

    def snapshot(self, *, subject: str) -> UsageSnapshot:
        """Returns all three counters for the current period."""
        return self.store.snapshot(subject=subject)


free_tier_rate_limiter = FreeTierRateLimiter()
