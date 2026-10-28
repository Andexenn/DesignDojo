"""API endpoints for discovering system design problem katas."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.dependencies import get_catalog_service
from app.schemas.catalog import ProblemListResponse
from app.services.catalog_service import CatalogService

router = APIRouter(prefix="/interview/problems", tags=["Problems"])


@router.get("", response_model=ProblemListResponse)
async def list_problems(
    service: CatalogService = Depends(get_catalog_service),
) -> ProblemListResponse:
    """List available system design interview problems with metadata."""
    return service.list_problems()
