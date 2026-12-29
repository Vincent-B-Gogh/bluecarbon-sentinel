"""API v1 router assembly."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.v1 import auth, ecowatch, field_references, health, projects
from app.core.dependencies import verify_browser_origin

api_v1_router = APIRouter(prefix="/api/v1", dependencies=[Depends(verify_browser_origin)])
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(projects.router)
api_v1_router.include_router(ecowatch.router)
api_v1_router.include_router(field_references.router)
