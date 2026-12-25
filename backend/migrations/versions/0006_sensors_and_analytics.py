"""Sensor datasets and deterministic anomaly analytics results tables.

Revision ID: 0006_sensors_and_analytics
Revises: 0005_agents_and_approvals
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_sensors_and_analytics"
down_revision: str | None = "0005_agents_and_approvals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sensor_datasets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "equipment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("equipment.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=250), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column(
            "columns_schema",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("time_range_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("time_range_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="uploaded"),
        sa.Column("quality_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "data_origin", sa.String(length=32), nullable=False, server_default="user_uploaded"
        ),
        sa.Column(
            "uploaded_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "status IN ('uploaded', 'queued', 'validating', 'analyzing', 'completed', 'failed')",
            name="ck_sensor_datasets_status",
        ),
        sa.CheckConstraint(
            "data_origin IN ('user_uploaded', 'synthetic_demo', 'public_benchmark')",
            name="ck_sensor_datasets_origin",
        ),
    )
    op.create_index(
        "idx_sensor_datasets_org_eq",
        "sensor_datasets",
        ["organization_id", "equipment_id", "created_at"],
    )

    op.create_table(
        "analysis_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sensor_dataset_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sensor_datasets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "equipment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("equipment.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("method", sa.String(length=64), nullable=False),
        sa.Column("summary_stats", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "anomalies",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("anomaly_count", sa.Integer(), nullable=False, default=0, server_default="0"),
        sa.Column("fault_predictions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("trend_observations", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "is_experimental", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("execution_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("idx_analysis_results_dataset", "analysis_results", ["sensor_dataset_id"])


def downgrade() -> None:
    op.drop_table("analysis_results")
    op.drop_table("sensor_datasets")
