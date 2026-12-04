"""Master API router aggregating all versioned sub-routers."""

from __future__ import annotations

from fastapi import APIRouter

from designdojo.api.v1.auth import router as auth_router
from designdojo.api.v1.config import router as config_router
from designdojo.api.v1.interview import router as interview_router
from designdojo.api.v1.problems import router as problems_router
from designdojo.api.v1.system import router as system_router
from designdojo.api.v1.traces import router as traces_router

api_router = APIRouter()

api_router.include_router(system_router)
api_router.include_router(config_router)
api_router.include_router(problems_router)
api_router.include_router(interview_router)
api_router.include_router(traces_router)
api_router.include_router(auth_router)
