"""Health check response schema."""

from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Service health status."""

    status: str
    database: str
    app_name: str
