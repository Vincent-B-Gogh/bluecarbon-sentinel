"""Health check endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session as DBSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    response: Response,
    db: DBSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Verify API availability and database connectivity."""
    try:
        db.execute(text("SELECT 1"))
        return HealthResponse(status="ok", database="ok", app_name=settings.bcs_app_name)
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(status="degraded", database="error", app_name=settings.bcs_app_name)
