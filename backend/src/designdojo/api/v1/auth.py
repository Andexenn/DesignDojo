"""Cloud-only account endpoints: signup, login, refresh rotation, logout and me."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from designdojo.config import settings
from designdojo.core.dependencies import get_auth_service
from designdojo.core.rate_limiter import extract_client_ip, free_tier_rate_limiter
from designdojo.schemas.auth import (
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
            client_ip=extract_client_ip(request),
            limit_per_hour=settings.auth_rate_limit_per_hour,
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
