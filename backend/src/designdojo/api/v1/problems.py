"""API endpoints for discovering system design problem katas."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from designdojo.core.dependencies import get_catalog_service
from designdojo.schemas.catalog import ProblemListResponse
from designdojo.services.catalog_service import CatalogService

router = APIRouter(prefix="/interview/problems", tags=["Problems"])


@router.get("", response_model=ProblemListResponse)
async def list_problems(
    service: CatalogService = Depends(get_catalog_service),
) -> ProblemListResponse:
    """List available system design interview problems with metadata."""
    return service.list_problems()
