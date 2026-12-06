"""Cloud-only account endpoints: signup, login, refresh rotation, logout and me."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from designdojo.config import Settings, settings
from designdojo.core.auth import AuthTokenError
from designdojo.core.dependencies import (
    get_auth_service,
    get_checkpointer,
    get_settings,
)
from designdojo.core.rate_limiter import (
    PacerConfig,
    extract_client_ip,
    free_tier_rate_limiter,
    ip_subject,
)
from designdojo.core.session_access import identity_from_token
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.schemas.auth import (
    ClaimGuestRequest,
    ClaimGuestResponse,
    LoginRequest,
    RefreshRequest,
    SignupRequest,
    TokenPair,
    UserOut,
)
from designdojo.services.auth_service import AuthError, AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])
_bearer = HTTPBearer(auto_error=False)


def _require_auth_enabled() -> None:
    if not settings.resolved_auth_enabled:
        raise HTTPException(
            status_code=404,
            detail="Authentication is not enabled on this deployment.",
        )


def _rate_limit(request: Request) -> None:
    if settings.deployment_mode == "cloud":
        free_tier_rate_limiter.check_and_record(
            bucket="auth",
            subject=ip_subject(request),
            limit_per_hour=settings.auth_rate_limit_per_hour,
            pacer=PacerConfig(
                burst=settings.auth_rate_limit_burst,
                interval_seconds=settings.auth_rate_limit_interval_seconds,
            ),
        )


def _http_error(exc: AuthError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.post(
    "/signup",
    response_model=TokenPair,
    status_code=201,
    dependencies=[Depends(_require_auth_enabled)],
)
async def signup(
    payload: SignupRequest,
    request: Request,
    service: AuthService = Depends(get_auth_service),
) -> TokenPair:
    _rate_limit(request)
    try:
        return await asyncio.to_thread(
            service.signup,
            payload.email,
            payload.password,
            payload.display_name,
            user_agent=request.headers.get("user-agent", ""),
            ip_address=extract_client_ip(request),
        )
    except AuthError as exc:
        raise _http_error(exc) from exc


@router.post(
    "/login",
    response_model=TokenPair,
    dependencies=[Depends(_require_auth_enabled)],
)
async def login(
    payload: LoginRequest,
    request: Request,
    service: AuthService = Depends(get_auth_service),
) -> TokenPair:
    _rate_limit(request)
    try:
        return await asyncio.to_thread(
            service.login,
            payload.email,
            payload.password,
            user_agent=request.headers.get("user-agent", ""),
            ip_address=extract_client_ip(request),
        )
    except AuthError as exc:
        raise _http_error(exc) from exc


@router.post(
    "/refresh",
    response_model=TokenPair,
    dependencies=[Depends(_require_auth_enabled)],
)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    service: AuthService = Depends(get_auth_service),
) -> TokenPair:
    _rate_limit(request)
    try:
        return await asyncio.to_thread(
            service.refresh,
            payload.refresh_token,
            user_agent=request.headers.get("user-agent", ""),
            ip_address=extract_client_ip(request),
        )
    except AuthError as exc:
        raise _http_error(exc) from exc


@router.post(
    "/logout",
    status_code=204,
    dependencies=[Depends(_require_auth_enabled)],
)
async def logout(
    payload: RefreshRequest,
    service: AuthService = Depends(get_auth_service),
) -> Response:
    await asyncio.to_thread(service.logout, payload.refresh_token)
    return Response(status_code=204)


@router.post(
    "/claim-guest",
    response_model=ClaimGuestResponse,
    dependencies=[Depends(_require_auth_enabled)],
)
async def claim_guest(
    payload: ClaimGuestRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    service: AuthService = Depends(get_auth_service),
    chk: InterviewCheckpointer = Depends(get_checkpointer),
    cfg_settings: Settings = Depends(get_settings),
) -> ClaimGuestResponse:
    """Adopts the guest sessions behind ``guest_token`` onto the signed-in account.

    The caller must present a valid user access token and the guest token that created
    the sessions. An access token is rejected as a guest token, so a session can only be
    adopted by the guest identity that owns it. Repeating the call is a no-op.
    """
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    try:
        guest = identity_from_token(payload.guest_token, cfg_settings)
    except (AuthTokenError, ValueError) as exc:
        raise HTTPException(
            status_code=401, detail="Invalid or expired guest token."
        ) from exc
    if guest.kind != "guest":
        raise HTTPException(status_code=401, detail="Invalid guest token.")

    try:
        user = await asyncio.to_thread(service.me, credentials.credentials)
    except AuthError as exc:
        raise _http_error(exc) from exc

    claimed = await asyncio.to_thread(
        chk.claim_guest_sessions,
        user_id=str(user["user_id"]),
        guest_id=guest.id,
    )
    return ClaimGuestResponse(claimed=claimed)


@router.get(
    "/me",
    response_model=UserOut,
    dependencies=[Depends(_require_auth_enabled)],
)
async def me(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    service: AuthService = Depends(get_auth_service),
) -> UserOut:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    try:
        user = await asyncio.to_thread(service.me, credentials.credentials)
    except AuthError as exc:
        raise _http_error(exc) from exc
    return UserOut(
        user_id=str(user["user_id"]),
        email=str(user["email"]),
        display_name=str(user.get("display_name") or ""),
        created_at=str(user["created_at"]),
    )
