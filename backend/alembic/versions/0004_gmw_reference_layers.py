"""Add reference_layers table for external mangrove reference dataset provenance.

Revision ID: 0004_gmw_reference_layers
Revises: 0003_ecowatch_monitoring_runs
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_gmw_reference_layers"
down_revision: str | Sequence[str] | None = "0003_ecowatch_monitoring_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reference_layers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("monitoring_run_id", sa.String(length=36), nullable=True),
        sa.Column("boundary_id", sa.String(length=36), nullable=False),
        sa.Column("boundary_version", sa.Integer(), nullable=False),
        sa.Column("provenance_class", sa.String(length=32), nullable=False),
        sa.Column("dataset_name", sa.String(length=128), nullable=False),
        sa.Column("dataset_release", sa.String(length=32), nullable=False),
        sa.Column("publisher", sa.String(length=160), nullable=False),
        sa.Column("doi", sa.String(length=128), nullable=False),
        sa.Column("source_url", sa.String(length=255), nullable=False),
        sa.Column("reference_year", sa.Integer(), nullable=False),
        sa.Column("original_resolution_m", sa.Integer(), nullable=False),
        sa.Column("original_crs", sa.String(length=32), nullable=False),
        sa.Column("local_analysis_crs", sa.String(length=32), nullable=False),
        sa.Column("local_resolution_m", sa.Integer(), nullable=False),
        sa.Column("source_file_identifier", sa.String(length=255), nullable=False),
        sa.Column("artifact_relpath", sa.String(length=255), nullable=True),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=True),
        sa.Column("license", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=48), nullable=False),
        sa.Column("processing_operations_json", sa.Text(), nullable=True),
        sa.Column("warnings_json", sa.Text(), nullable=True),
        sa.Column("spatial_summary_json", sa.Text(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["boundary_id"], ["project_boundaries.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["monitoring_run_id"], ["monitoring_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reference_layers_project_id", "reference_layers", ["project_id"], unique=False)
    op.create_index(
        "ix_reference_layers_monitoring_run_id", "reference_layers", ["monitoring_run_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_reference_layers_monitoring_run_id", table_name="reference_layers")
    op.drop_index("ix_reference_layers_project_id", table_name="reference_layers")
    op.drop_table("reference_layers")
