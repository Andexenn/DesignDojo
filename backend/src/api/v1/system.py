"""System status and health check endpoints."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["System"])


@router.get("/health")
async def health():
    """Returns application health status."""
    return {"status": "healthy"}
