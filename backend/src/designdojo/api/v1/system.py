"""System status, health check, and empirical benchmark endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from designdojo.constants.benchmarks import get_benchmark_summary

router = APIRouter(tags=["System"])


@router.get("/health")
async def health():
    """Returns application health status."""
    return {"status": "healthy"}


@router.get("/api/benchmarks")
async def get_benchmarks() -> dict[str, Any]:
    """Returns verified 9-model empirical benchmark data, OpenJev A/B proof, and presets."""
    return get_benchmark_summary()
