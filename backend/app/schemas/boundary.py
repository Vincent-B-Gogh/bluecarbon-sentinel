"""Pydantic schemas for versioned project GeoJSON boundaries."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class BoundaryResponse(BaseModel):
    """Full project boundary record including normalized GeoJSON geometry."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    version: int
    geometry_type: str
    geometry: dict[str, Any]
    crs: str
    calculated_area_ha: float
    perimeter_m: float
    measurement_method: str
    area_basis: str = "geometric_boundary_only"
    source: str
    created_by: str
    created_at: datetime


class BoundarySummaryResponse(BaseModel):
    """Boundary metadata entry used in version history listings."""

    id: str
    project_id: str
    version: int
    geometry_type: str
    crs: str
    calculated_area_ha: float
    perimeter_m: float
    measurement_method: str
    source: str
    created_by: str
    created_at: datetime
    is_current: bool


class BoundaryHistoryResponse(BaseModel):
    """Ordered version history (newest version first)."""

    project_id: str
    current_version: int | None
    ordering: str = "version_desc"
    items: list[BoundarySummaryResponse]
