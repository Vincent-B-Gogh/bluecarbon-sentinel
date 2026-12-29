"""Versioned project geographic boundary ORM model."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.security import utc_now


class ProjectBoundary(Base):
    """Immutable versioned GeoJSON boundary for a mangrove project."""

    __tablename__ = "project_boundaries"
    __table_args__ = (
        UniqueConstraint("project_id", "version", name="uq_project_boundary_version"),
        CheckConstraint("version >= 1", name="ck_project_boundaries_version_positive"),
        CheckConstraint("calculated_area_ha > 0", name="ck_project_boundaries_area_positive"),
        CheckConstraint("perimeter_m > 0", name="ck_project_boundaries_perimeter_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    geometry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    geometry_geojson: Mapped[str] = mapped_column(Text, nullable=False)
    crs: Mapped[str] = mapped_column(String(32), nullable=False, default="EPSG:4326")
    calculated_area_ha: Mapped[float] = mapped_column(Float, nullable=False)
    perimeter_m: Mapped[float] = mapped_column(Float, nullable=False)
    measurement_method: Mapped[str] = mapped_column(
        String(120), nullable=False, default="WGS84 geodesic (pyproj.Geod)"
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="geojson_upload")
    created_by: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    project = relationship("Project", back_populates="boundaries")
    creator = relationship("User")
