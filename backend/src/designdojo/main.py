"""DesignDojo FastAPI Application Entrypoint.

Provides the application factory `create_app()`, mounts versioned API routers,
and serves static web UI assets.
"""

from __future__ import annotations

import asyncio
import html
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from designdojo.api.router import api_router
from designdojo.config import Settings, settings
from designdojo.core.ssh_tunnel import SshTunnelConfig, ssh_tunnel_manager
from designdojo.core.usage_store import QuotaExceeded
from designdojo.graph.checkpointer import checkpointer
from designdojo.llm.http_pool import shutdown_http_pools, startup_http_pools
from designdojo.observability.store import trace_store
from designdojo.services.interview_service import InterviewService

logger = logging.getLogger("designdojo.main")

# Fail closed: cloud deployments need AUTH_JWT_SECRET because it signs both account
# access tokens and guest session tokens. Local mode may generate an ephemeral dev
# secret; cloud never falls back silently.
if settings.deployment_mode == "cloud":
    _ = settings.resolved_auth_jwt_secret


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Manages shared HTTP pools, optional local SSH tunnel, and app-scoped singletons."""
    await startup_http_pools()
    application.state.interview_service = InterviewService(checkpointer=checkpointer)
    # Enforce TRACES_KEEP_LAST_N on boot; the tracer also prunes every N writes so a
    # long-running process stays bounded without scanning the table on every turn.
    try:
        await asyncio.to_thread(trace_store.prune_old_traces)
    except Exception as exc:  # noqa: BLE001 - retention must never block startup
        logger.warning("Startup trace prune failed (continuing): %s", exc)
    if (
        settings.deployment_mode == "local"
        and settings.ssh_tunnel_enabled
        and settings.ssh_tunnel_host.strip()
    ):
        try:
            ssh_tunnel_manager.connect(
                SshTunnelConfig(
                    host=settings.ssh_tunnel_host,
                    local_port=settings.ssh_tunnel_local_port,
                    remote_host=settings.ssh_tunnel_remote_host,
                    remote_port=settings.ssh_tunnel_remote_port,
                    user=settings.ssh_tunnel_user,
                    port=settings.ssh_tunnel_port,
                    identity_file=settings.ssh_tunnel_identity_file,
                )
            )
        except Exception as exc:
            logger.warning("Startup SSH tunnel failed (continuing without tunnel): %s", exc)
    try:
        yield
    finally:
        ssh_tunnel_manager.disconnect()
        await shutdown_http_pools()


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Application factory for DesignDojo backend service."""
    cfg = custom_settings or settings

    application = FastAPI(
        title="DesignDojo API",
        description="Backend service for DesignDojo - The AI System Design Interview Panel",
        version="0.2.0",
        lifespan=lifespan,
    )
    application.state.interview_service = InterviewService(checkpointer=checkpointer)

    @application.exception_handler(QuotaExceeded)
    async def _quota_exceeded_handler(
        request: Request, exc: QuotaExceeded
    ) -> JSONResponse:
        """Return the standard 429 headers plus a machine-readable quota body."""
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, **exc.payload},
            headers=exc.headers,
        )

    # CORS configuration (never pair wildcard '*' with allow_credentials=True per Fetch/CORS spec)
    cors_origins = cfg.cors_origins_list or ["*"]
    is_wildcard_cors = cors_origins == ["*"]
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=not is_wildcard_cors,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include modular API routers
    application.include_router(api_router)

    # Mount static files for packaged web client if compiled assets are present
    static_dir = Path(__file__).resolve().parent / "static"
    index_html_path = static_dir / "index.html"
    if index_html_path.is_file():
        raw_index_html = index_html_path.read_text(encoding="utf-8")

        @application.get("/", include_in_schema=False)
        async def serve_index(request: Request) -> HTMLResponse:
            origin = html.escape(str(request.base_url).rstrip("/"), quote=True)
            rendered = raw_index_html.replace(
                'content="http://localhost:3000/og-image.png"',
                f'content="{origin}/og-image.png"',
            ).replace(
                'content="/og-image.png"',
                f'content="{origin}/og-image.png"',
            )
            if 'property="og:url"' not in rendered:
                rendered = rendered.replace(
                    "</head>",
                    f'<meta property="og:url" content="{origin}/"/></head>',
                    1,
                )
            return HTMLResponse(content=rendered)

        application.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
    else:

        @application.get("/")
        async def root():
            return {
                "service": "DesignDojo API",
                "status": "online",
                "version": "0.2.0",
                "stage": "Week 1 - Day 6 Automated Eval Harness",
            }

    return application


# Global application instance for ASGI servers (Uvicorn) and tests
app = create_app()
