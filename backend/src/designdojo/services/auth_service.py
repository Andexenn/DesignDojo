"""Account lifecycle: signup, login, refresh-token rotation and access-token checks.

Auth is a cloud capability. The service itself is mode-agnostic; the API router and
``auth_enabled`` decide whether it is reachable, so the packaged local app never
requires a login.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta

from designdojo.config import settings
from designdojo.core.auth import (
    AuthTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from designdojo.schemas.auth import TokenPair
from designdojo.services.auth_store import AuthStore, utcnow

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(Exception):
    """A client-facing auth failure with an HTTP status code."""

    def __init__(self, detail: str, status_code: int = 401) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


class AuthService:
    """Issues and rotates tokens; all persistence goes through :class:`AuthStore`."""

    def __init__(self, store: AuthStore | None = None) -> None:
        self.store = store or AuthStore()

    @property
    def _secret(self) -> str:
        return settings.resolved_auth_jwt_secret

    def _issue(
        self,
        user_id: str,
        *,
        family_id: str | None = None,
        user_agent: str = "",
        ip_address: str = "",
    ) -> tuple[TokenPair, str]:
        access_ttl = max(1, int(settings.auth_access_token_minutes)) * 60
        access_token = create_access_token(
            user_id=user_id,
            secret=self._secret,
            ttl_seconds=access_ttl,
        )
        refresh_plain, refresh_hash = new_refresh_token()
        token_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        expires_at = (
            now + timedelta(days=max(1, int(settings.auth_refresh_token_days)))
        ).isoformat()
        self.store.insert_refresh_token(
            token_id=token_id,
            user_id=user_id,
            token_hash=refresh_hash,
            family_id=family_id or str(uuid.uuid4()),
            expires_at=expires_at,
            created_at=now.isoformat(),
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return (
            TokenPair(
                access_token=access_token,
                expires_in=access_ttl,
                refresh_token=refresh_plain,
            ),
            token_id,
        )

    def signup(
        self,
        email: str,
        password: str,
        display_name: str = "",
        *,
        user_agent: str = "",
        ip_address: str = "",
    ) -> TokenPair:
        normalized_email = (email or "").strip().lower()
        if not _EMAIL_RE.match(normalized_email):
            raise AuthError("Enter a valid email address.", 422)
        min_length = max(1, int(settings.auth_password_min_length))
        if len(password or "") < min_length:
            raise AuthError(
                f"Password must be at least {min_length} characters.", 422
            )
        if self.store.get_user_by_email(normalized_email) is not None:
            raise AuthError("An account with this email already exists.", 409)

        user_id = str(uuid.uuid4())
        try:
            self.store.create_user(
                user_id=user_id,
                email=normalized_email,
                password_hash=hash_password(password),
                display_name=(display_name or "").strip()[:120],
                created_at=utcnow(),
            )
        except Exception as exc:  # unique-index race
            message = str(exc).lower()
            if "unique" in message or "duplicate" in message:
                raise AuthError(
                    "An account with this email already exists.", 409
                ) from exc
            raise
        pair, _ = self._issue(
            user_id, user_agent=user_agent, ip_address=ip_address
        )
        return pair

    def login(
        self,
        email: str,
        password: str,
        *,
        user_agent: str = "",
        ip_address: str = "",
    ) -> TokenPair:
        user = self.store.get_user_by_email((email or "").strip().lower())
        stored_hash = (user or {}).get("password_hash") or ""
        if not user or not stored_hash or not verify_password(password, stored_hash):
            raise AuthError("Invalid email or password.", 401)
        if user.get("disabled_at"):
            raise AuthError("This account is disabled.", 403)
        self.store.touch_last_login(user["user_id"], utcnow())
        pair, _ = self._issue(
            user["user_id"], user_agent=user_agent, ip_address=ip_address
        )
        return pair

    def refresh(
        self,
        refresh_token: str,
        *,
        user_agent: str = "",
        ip_address: str = "",
    ) -> TokenPair:
        row = self.store.get_refresh_token_by_hash(hash_refresh_token(refresh_token))
        if row is None:
            raise AuthError("Invalid refresh token.", 401)
        if row.get("revoked_at"):
            # A rotated/revoked token presented again means replay: kill the family.
            self.store.revoke_refresh_family(row["family_id"])
            raise AuthError("Refresh token reuse detected; session revoked.", 401)
        try:
            expires_at = datetime.fromisoformat(row["expires_at"])
        except (TypeError, ValueError) as exc:
            raise AuthError("Invalid refresh token.", 401) from exc
        if expires_at <= datetime.now(UTC):
            raise AuthError("Refresh token expired.", 401)

        pair, new_token_id = self._issue(
            row["user_id"],
            family_id=row["family_id"],
            user_agent=user_agent,
            ip_address=ip_address,
        )
        updated = self.store.revoke_refresh_token(
            row["token_id"], replaced_by=new_token_id
        )
        if updated == 0:  # lost a concurrent rotation race
            self.store.revoke_refresh_family(row["family_id"])
            raise AuthError("Refresh token reuse detected; session revoked.", 401)
        return pair

    def logout(self, refresh_token: str) -> None:
        row = self.store.get_refresh_token_by_hash(hash_refresh_token(refresh_token))
        if row is not None and not row.get("revoked_at"):
            self.store.revoke_refresh_token(row["token_id"])

    def me(self, access_token: str) -> dict:
        try:
            claims = decode_access_token(access_token, self._secret)
        except AuthTokenError as exc:
            raise AuthError("Invalid or expired access token.", 401) from exc
        user = self.store.get_user_by_id(str(claims.get("sub") or ""))
        if user is None or user.get("disabled_at"):
            raise AuthError("Account not found or disabled.", 401)
        return user


auth_store = AuthStore()
auth_service = AuthService(auth_store)
