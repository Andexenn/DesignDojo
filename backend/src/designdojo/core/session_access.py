"""Session ownership: the single place that decides who may read or write a session.

Cloud is multi-tenant, so every session request carries an identity: either a signed-in
user's access token or an anonymous guest token minted at session start. Local/packaged
deployments are single-user and keep the historical behaviour where the session id is the
only capability.

A share token is an opaque, hashed capability that grants read-only access to exactly one
session. It never grants turns, compaction, deletion or trace access.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Literal

from designdojo.config import Settings
from designdojo.core.auth import (
    TOKEN_TYPE_ACCESS,
    TOKEN_TYPE_GUEST,
    create_guest_token,
    decode_signed_token,
)

if TYPE_CHECKING:
    from designdojo.graph.checkpointer import InterviewCheckpointer

DENIED_DETAIL = "You do not have access to this interview session."


class AccessDenied(Exception):
    """Raised when the caller is not the owner and has no valid read-only share token."""

    def __init__(self, detail: str = DENIED_DETAIL) -> None:
        super().__init__(detail)
        self.detail = detail


@dataclass(frozen=True)
class SessionOwner:
    """A user or anonymous guest identity that can own interview sessions."""

    kind: Literal["user", "guest"]
    id: str


@dataclass(frozen=True)
class SessionAccess:
    """The result of an authorization check."""

    owner: SessionOwner | None
    is_owner: bool
    via_share: bool


def mint_guest_token(owner: SessionOwner, cfg: Settings) -> str:
    """Issues a guest session token for an anonymous owner."""
    return create_guest_token(
        guest_id=owner.id,
        secret=cfg.resolved_auth_jwt_secret,
        ttl_seconds=max(1, int(cfg.auth_guest_token_days)) * 86_400,
    )


def identity_from_token(token: str, cfg: Settings) -> SessionOwner:
    """Decodes a bearer token into a user or guest identity.

    Raises :class:`designdojo.core.auth.AuthTokenError` for expired, forged or
    wrong-purpose tokens.
    """
    claims = decode_signed_token(
        token,
        cfg.resolved_auth_jwt_secret,
        allowed_types=frozenset({TOKEN_TYPE_ACCESS, TOKEN_TYPE_GUEST}),
    )
    token_type = claims["type"]
    subject = str(claims["sub"])
    if token_type == TOKEN_TYPE_ACCESS:
        return SessionOwner("user", subject)
    if token_type == TOKEN_TYPE_GUEST:
        return SessionOwner("guest", subject)
    raise ValueError(f"Unsupported token type: {token_type}")


def guest_owner_for_start(
    owner: SessionOwner | None,
    cfg: Settings,
) -> tuple[SessionOwner | None, str | None]:
    """Resolves the owner for a new session and the guest token to hand back, if any.

    A signed-in user owns their session outright. In cloud mode an anonymous start gets a
    fresh guest identity (or keeps the one already presented in the request) plus a token
    the client must send back. Local mode stays ownerless and tokenless.
    """
    if not cfg.session_ownership_enforced:
        return owner, None
    if owner is None:
        owner = SessionOwner("guest", str(uuid.uuid4()))
    if owner.kind == "guest":
        return owner, mint_guest_token(owner, cfg)
    return owner, None


def new_share_token() -> tuple[str, str]:
    """Returns ``(plaintext, sha256_hex)`` for a share link token."""
    plaintext = secrets.token_urlsafe(32)
    return plaintext, hash_share_token(plaintext)


def hash_share_token(plaintext: str) -> str:
    """Share tokens are stored as SHA-256 hex, never in plaintext."""
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def share_expiry(cfg: Settings) -> str:
    """Returns the ISO-8601 expiry timestamp for a freshly created share token."""
    days = max(1, int(cfg.auth_share_token_days))
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def authorize_session(
    checkpointer: InterviewCheckpointer,
    session_id: str,
    *,
    owner: SessionOwner | None,
    share_token: str | None = None,
    write: bool = False,
    cfg: Settings,
) -> SessionAccess:
    """Authorizes one request against a session's stored owner.

    ``write=True`` permits only the owner (share links are read-only). Any missing,
    unowned or foreign session raises :class:`AccessDenied` so callers cannot tell a
    nonexistent session from somebody else's session.
    """
    if not cfg.session_ownership_enforced:
        return SessionAccess(owner=owner, is_owner=True, via_share=False)

    row = checkpointer.get_session_ownership(session_id)
    if row is None:
        raise AccessDenied()

    if owner is not None and _owner_matches(row, owner):
        return SessionAccess(owner=owner, is_owner=True, via_share=False)

    if not write and share_token and _share_matches(row, share_token):
        return SessionAccess(owner=None, is_owner=False, via_share=True)

    raise AccessDenied()


def _owner_matches(row: dict[str, str | None], owner: SessionOwner) -> bool:
    column = "owner_user_id" if owner.kind == "user" else "guest_id"
    stored = row.get(column) or ""
    return bool(stored) and hmac.compare_digest(stored, owner.id)


def _share_matches(row: dict[str, str | None], share_token: str) -> bool:
    stored = row.get("share_token_hash") or ""
    if not stored:
        return False
    expires_raw = row.get("share_expires_at") or ""
    try:
        expires_at = datetime.fromisoformat(expires_raw)
    except ValueError:
        return False
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC):
        return False
    return hmac.compare_digest(stored, hash_share_token(share_token))
