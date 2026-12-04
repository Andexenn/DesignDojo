"""Dependency-free auth primitives: scrypt passwords, HS256 JWTs and opaque refresh tokens.

Keeping these in the standard library avoids adding a crypto/JWT dependency to the
packaged app. HS256 is a symmetric algorithm: the same ``AUTH_JWT_SECRET`` signs and
verifies access tokens.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from typing import Any

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_JWT_ALG = "HS256"


class AuthTokenError(ValueError):
    """Raised when an access token is malformed, tampered with, or expired."""


class PasswordHashError(ValueError):
    """Raised when a stored password hash cannot be parsed."""


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def hash_password(password: str) -> str:
    """Hashes a password with scrypt and a per-user random salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return (
        f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}$"
        f"{_b64url_encode(salt)}${_b64url_encode(derived)}"
    )


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verification of a scrypt hash produced by :func:`hash_password`."""
    try:
        scheme, n_raw, r_raw, p_raw, salt_raw, hash_raw = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = _b64url_decode(salt_raw)
        expected = _b64url_decode(hash_raw)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_raw),
            r=int(r_raw),
            p=int(p_raw),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except (ValueError, TypeError, PasswordHashError):
        return False


def create_access_token(
    *,
    user_id: str,
    secret: str,
    ttl_seconds: int,
    now: int | None = None,
) -> str:
    """Creates a compact HS256 JWT access token."""
    issued_at = int(time.time() if now is None else now)
    header = {"alg": _JWT_ALG, "typ": "JWT"}
    payload = {
        "sub": user_id,
        "iat": issued_at,
        "exp": issued_at + max(1, int(ttl_seconds)),
        "jti": str(uuid.uuid4()),
        "type": "access",
    }
    segments = [
        _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8")),
        _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")),
    ]
    signing_input = ".".join(segments)
    signature = hmac.new(
        secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256
    ).digest()
    return f"{signing_input}.{_b64url_encode(signature)}"


def decode_access_token(
    token: str,
    secret: str,
    *,
    now: int | None = None,
) -> dict[str, Any]:
    """Verifies an HS256 access token and returns its claims."""
    try:
        header_raw, payload_raw, signature_raw = token.split(".")
        signing_input = f"{header_raw}.{payload_raw}"
        expected = hmac.new(
            secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(expected, _b64url_decode(signature_raw)):
            raise AuthTokenError("Invalid token signature.")

        header = json.loads(_b64url_decode(header_raw))
        payload = json.loads(_b64url_decode(payload_raw))
        if not isinstance(header, dict) or header.get("alg") != _JWT_ALG:
            raise AuthTokenError("Unsupported token algorithm.")
        if not isinstance(payload, dict) or payload.get("type") != "access":
            raise AuthTokenError("Not an access token.")

        expires_at = int(payload.get("exp", 0) or 0)
        current = int(time.time() if now is None else now)
        if current >= expires_at:
            raise AuthTokenError("Access token expired.")
        if not payload.get("sub"):
            raise AuthTokenError("Access token is missing a subject.")
        return payload
    except AuthTokenError:
        raise
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise AuthTokenError("Malformed access token.") from exc


def new_refresh_token() -> tuple[str, str]:
    """Returns ``(plaintext, sha256_hex)`` for an opaque refresh token."""
    plaintext = secrets.token_urlsafe(48)
    return plaintext, hash_refresh_token(plaintext)


def hash_refresh_token(plaintext: str) -> str:
    """Refresh tokens are stored as SHA-256 hex, never in plaintext."""
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()
