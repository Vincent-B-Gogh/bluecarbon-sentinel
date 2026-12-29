"""Add monitoring_runs table for EcoWatch satellite analyses.

Revision ID: 0003_ecowatch_monitoring_runs
Revises: 0002_project_boundaries
Create Date: 2026-12-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_ecowatch_monitoring_runs"
down_revision: str | Sequence[str] | None = "0002_project_boundaries"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "monitoring_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("boundary_id", sa.String(length=36), nullable=False),
        sa.Column("boundary_version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("stac_collection", sa.String(length=64), nullable=False),
        sa.Column("t1_item_id", sa.String(length=160), nullable=False),
        sa.Column("t2_item_id", sa.String(length=160), nullable=False),
        sa.Column("t1_acquired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("t2_acquired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("max_cloud_cover", sa.Float(), nullable=False),
        sa.Column("analysis_crs", sa.String(length=32), nullable=True),
        sa.Column("output_resolution_m", sa.Integer(), nullable=False),
        sa.Column("cloud_mask_method", sa.String(length=160), nullable=False),
        sa.Column("t1_metadata_json", sa.Text(), nullable=True),
        sa.Column("t2_metadata_json", sa.Text(), nullable=True),
        sa.Column("results_json", sa.Text(), nullable=True),
        sa.Column("model_status", sa.String(length=48), nullable=False),
        sa.Column("model_info_json", sa.Text(), nullable=True),
        sa.Column("warnings_json", sa.Text(), nullable=True),
        sa.Column("software_versions_json", sa.Text(), nullable=True),
        sa.Column("run_relpath", sa.String(length=255), nullable=True),
        sa.Column("manifest_relpath", sa.String(length=255), nullable=True),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=True),
        sa.Column("report_relpath", sa.String(length=255), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["boundary_id"], ["project_boundaries.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_monitoring_runs_project_id", "monitoring_runs", ["project_id"], unique=False)
    op.create_index("ix_monitoring_runs_created_by", "monitoring_runs", ["created_by"], unique=False)
    op.create_index("ix_monitoring_runs_status", "monitoring_runs", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_monitoring_runs_status", table_name="monitoring_runs")
    op.drop_index("ix_monitoring_runs_created_by", table_name="monitoring_runs")
    op.drop_index("ix_monitoring_runs_project_id", table_name="monitoring_runs")
    op.drop_table("monitoring_runs")
