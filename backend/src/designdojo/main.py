"""DesignDojo FastAPI Application Entrypoint.

Provides the application factory `create_app()`, mounts versioned API routers,
and serves static web UI assets.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from designdojo.api.router import api_router
from designdojo.config import Settings, settings
from designdojo.graph.checkpointer import checkpointer
from designdojo.llm.http_pool import shutdown_http_pools, startup_http_pools
from designdojo.services.interview_service import InterviewService


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Manages shared HTTP connection pools and app-scoped service singletons."""
    await startup_http_pools()
    application.state.interview_service = InterviewService(checkpointer=checkpointer)
    try:
        yield
    finally:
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

    # CORS configuration allowing frontend origin
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include modular API routers
    application.include_router(api_router)

    # Mount static files for packaged web client if compiled assets are present
    static_dir = Path(__file__).resolve().parent / "static"
    if (static_dir / "index.html").is_file():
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
