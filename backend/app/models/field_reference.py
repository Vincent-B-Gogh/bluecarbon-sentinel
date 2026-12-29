"""Lightweight field-reference observation ORM model for future independent validation."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.security import utc_now

FIELD_OBSERVATION_METHODS = (
    "FIELD_VISIT",
    "FIELD_VISIT_GROUND",
    "FIELD_VISIT_BOAT",
    "FIELD_VISIT_DRONE",
    "DESK_INTERPRETATION",
    "DESK_INTERPRETATION_HIGH_RES",
    "EXTERNAL_SURVEY_IMPORT",
)

FIELD_REVIEW_STATUSES = (
    "UNREVIEWED",
    "ACCEPTED",
    "REJECTED",
    "REVIEWED_ELIGIBLE",
    "REVIEWED_EXCLUDED",
)

HABITAT_CLASSES = (
    "water",
    "mangrove",
    "saltmarsh",
    "seagrass",
    "tidal_flat",
    "other_land",
    "freshwater",
    "non_mangrove",
)


class FieldReferenceObservation(Base):
    """Stores genuine imported field-reference point records with provenance and review state.

    Imported records always start as UNREVIEWED and carry provenance_class='FIELD_REFERENCE'.
    They are never automatically treated as independently verified ground truth upon upload.
    """

    __tablename__ = "field_reference_observations"
    __table_args__ = (
        UniqueConstraint("project_id", "observation_id", name="uq_field_ref_project_obs_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    observation_id: Mapped[str] = mapped_column(String(96), nullable=False)
    observation_date: Mapped[date] = mapped_column(Date, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    observed_habitat_class: Mapped[str] = mapped_column(String(48), nullable=False)
    observation_method: Mapped[str] = mapped_column(String(48), nullable=False)
    observer_or_source: Mapped[str] = mapped_column(String(160), nullable=False)
    positional_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_identifier: Mapped[str | None] = mapped_column(String(160), nullable=True)
    sample_id: Mapped[str | None] = mapped_column(String(96), index=True, nullable=True)
    monitoring_run_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)

    provenance_class: Mapped[str] = mapped_column(String(32), nullable=False, default="FIELD_REFERENCE")
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNREVIEWED")
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_format: Mapped[str] = mapped_column(String(16), nullable=False)  # csv | geojson
    source_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)

    imported_by: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reviewed_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    project = relationship("Project")
