"""Add project_boundaries table for versioned GeoJSON boundaries.

Revision ID: 0002_project_boundaries
Revises: 0001_initial_schema
Create Date: 2026-12-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_project_boundaries"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "project_boundaries",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("geometry_type", sa.String(length=32), nullable=False),
        sa.Column("geometry_geojson", sa.Text(), nullable=False),
        sa.Column("crs", sa.String(length=32), nullable=False),
        sa.Column("calculated_area_ha", sa.Float(), nullable=False),
        sa.Column("perimeter_m", sa.Float(), nullable=False),
        sa.Column("measurement_method", sa.String(length=120), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name="ck_project_boundaries_version_positive"),
        sa.CheckConstraint("calculated_area_ha > 0", name="ck_project_boundaries_area_positive"),
        sa.CheckConstraint("perimeter_m > 0", name="ck_project_boundaries_perimeter_positive"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "version", name="uq_project_boundary_version"),
    )
    op.create_index("ix_project_boundaries_project_id", "project_boundaries", ["project_id"], unique=False)
    op.create_index("ix_project_boundaries_created_by", "project_boundaries", ["created_by"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_project_boundaries_created_by", table_name="project_boundaries")
    op.drop_index("ix_project_boundaries_project_id", table_name="project_boundaries")
    op.drop_table("project_boundaries")
