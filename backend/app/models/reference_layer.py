"""External mangrove reference dataset provenance ORM model."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.security import utc_now


class ReferenceLayer(Base):
    """Stores provenance and spatial summaries for external reference products (e.g. GMW v4.1.12)."""

    __tablename__ = "reference_layers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    monitoring_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("monitoring_runs.id", ondelete="CASCADE"), index=True, nullable=True
    )
    boundary_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("project_boundaries.id", ondelete="RESTRICT"), nullable=False
    )
    boundary_version: Mapped[int] = mapped_column(Integer, nullable=False)

    provenance_class: Mapped[str] = mapped_column(String(32), nullable=False, default="REFERENCE_PRODUCT")
    dataset_name: Mapped[str] = mapped_column(String(128), nullable=False)
    dataset_release: Mapped[str] = mapped_column(String(32), nullable=False)
    publisher: Mapped[str] = mapped_column(String(160), nullable=False)
    doi: Mapped[str] = mapped_column(String(128), nullable=False)
    source_url: Mapped[str] = mapped_column(String(255), nullable=False)
    reference_year: Mapped[int] = mapped_column(Integer, nullable=False)

    original_resolution_m: Mapped[int] = mapped_column(Integer, nullable=False)
    original_crs: Mapped[str] = mapped_column(String(32), nullable=False)
    local_analysis_crs: Mapped[str] = mapped_column(String(32), nullable=False)
    local_resolution_m: Mapped[int] = mapped_column(Integer, nullable=False)

    source_file_identifier: Mapped[str] = mapped_column(String(255), nullable=False)
    artifact_relpath: Mapped[str | None] = mapped_column(String(255), nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    license: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(48), nullable=False, default="AVAILABLE")

    processing_operations_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    spatial_summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    project = relationship("Project")
    monitoring_run = relationship("MonitoringRun")
    boundary = relationship("ProjectBoundary")
