"""Add sample_id and monitoring_run_id columns to field_reference_observations.

Revision ID: 0006_fieldtrace_lite_links
Revises: 0005_field_reference_observations
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_fieldtrace_lite_links"
down_revision: str | Sequence[str] | None = "0005_field_reference_observations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "field_reference_observations",
        sa.Column("sample_id", sa.String(length=96), nullable=True),
    )
    op.add_column(
        "field_reference_observations",
        sa.Column("monitoring_run_id", sa.String(length=36), nullable=True),
    )
    op.create_index(
        "ix_field_reference_observations_sample_id",
        "field_reference_observations",
        ["sample_id"],
        unique=False,
    )
    op.create_index(
        "ix_field_reference_observations_monitoring_run_id",
        "field_reference_observations",
        ["monitoring_run_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_field_reference_observations_monitoring_run_id",
        table_name="field_reference_observations",
    )
    op.drop_index(
        "ix_field_reference_observations_sample_id",
        table_name="field_reference_observations",
    )
    op.drop_column("field_reference_observations", "monitoring_run_id")
    op.drop_column("field_reference_observations", "sample_id")
