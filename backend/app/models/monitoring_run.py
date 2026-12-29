"""EcoWatch satellite monitoring run ORM model."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.security import utc_now

RUN_STATUSES = ("PENDING", "RUNNING", "COMPLETED", "FAILED")


class MonitoringRun(Base):
    """Persistent EcoWatch multi-date Sentinel-2 monitoring & evidence run."""

    __tablename__ = "monitoring_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    boundary_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("project_boundaries.id", ondelete="RESTRICT"), nullable=False
    )
    boundary_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", index=True)

    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="aws_earth_search")
    stac_collection: Mapped[str] = mapped_column(String(64), nullable=False, default="sentinel-2-l2a")
    t1_item_id: Mapped[str] = mapped_column(String(160), nullable=False)
    t2_item_id: Mapped[str] = mapped_column(String(160), nullable=False)
    t1_acquired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    t2_acquired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    max_cloud_cover: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)

    analysis_crs: Mapped[str | None] = mapped_column(String(32), nullable=True)
    output_resolution_m: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    cloud_mask_method: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
        default="Sentinel-2 L2A SCL (valid={4,5,6}; excluded={0,1,2,3,7,8,9,10,11})",
    )

    t1_metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    t2_metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    results_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_status: Mapped[str] = mapped_column(String(48), nullable=False, default="NOT_EVALUATED")
    model_info_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    software_versions_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    run_relpath: Mapped[str | None] = mapped_column(String(255), nullable=True)
    manifest_relpath: Mapped[str | None] = mapped_column(String(255), nullable=True)
    manifest_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    report_relpath: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project = relationship("Project")
    boundary = relationship("ProjectBoundary")
    creator = relationship("User")
