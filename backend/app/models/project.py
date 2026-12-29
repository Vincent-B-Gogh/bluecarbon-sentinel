"""Environmental MRV project ORM model."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.security import utc_now

SUPPORTED_ECOSYSTEMS = ("MANGROVE",)
PROJECT_STATUSES = ("DRAFT", "ACTIVE", "ARCHIVED")


class Project(Base):
    """Mangrove restoration or conservation project metadata."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_projects_lat_lon_pair",
        ),
        CheckConstraint("area_ha IS NULL OR area_ha > 0", name="ck_projects_area_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    ecosystem: Mapped[str] = mapped_column(String(32), nullable=False, default="MANGROVE")
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="IN")
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    district: Mapped[str | None] = mapped_column(String(100), nullable=True)
    site_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    area_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    created_by: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    memberships = relationship("ProjectMembership", back_populates="project", cascade="all, delete-orphan")
    boundaries = relationship(
        "ProjectBoundary",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ProjectBoundary.version.desc()",
    )
    creator = relationship("User")
