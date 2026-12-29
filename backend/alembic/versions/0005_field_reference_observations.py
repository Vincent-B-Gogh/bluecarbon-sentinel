"""Add field_reference_observations table for future independent validation imports.

Revision ID: 0005_field_reference_observations
Revises: 0004_gmw_reference_layers
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_field_reference_observations"
down_revision: str | Sequence[str] | None = "0004_gmw_reference_layers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "field_reference_observations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("observation_id", sa.String(length=96), nullable=False),
        sa.Column("observation_date", sa.Date(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("observed_habitat_class", sa.String(length=48), nullable=False),
        sa.Column("observation_method", sa.String(length=48), nullable=False),
        sa.Column("observer_or_source", sa.String(length=160), nullable=False),
        sa.Column("positional_accuracy_m", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("evidence_identifier", sa.String(length=160), nullable=True),
        sa.Column("provenance_class", sa.String(length=32), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("source_format", sa.String(length=16), nullable=False),
        sa.Column("source_filename", sa.String(length=255), nullable=True),
        sa.Column("source_sha256", sa.String(length=64), nullable=True),
        sa.Column("imported_by", sa.String(length=36), nullable=False),
        sa.Column("reviewed_by", sa.String(length=36), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["imported_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "observation_id", name="uq_field_ref_project_obs_id"),
    )
    op.create_index(
        "ix_field_reference_observations_project_id",
        "field_reference_observations",
        ["project_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_field_reference_observations_project_id",
        table_name="field_reference_observations",
    )
    op.drop_table("field_reference_observations")
