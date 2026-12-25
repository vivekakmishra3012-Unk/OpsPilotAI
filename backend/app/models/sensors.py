"""SQLAlchemy 2 ORM models for uploaded sensor CSV datasets and analytics results."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class SensorDataset(Base):
    __tablename__ = "sensor_datasets"
    __table_args__ = (
        CheckConstraint(
            "status IN ('uploaded', 'queued', 'validating', 'analyzing', 'completed', 'failed')",
            name="ck_sensor_datasets_status",
        ),
        CheckConstraint(
            "data_origin IN ('user_uploaded', 'synthetic_demo', 'public_benchmark')",
            name="ck_sensor_datasets_origin",
        ),
        Index("idx_sensor_datasets_org_eq", "organization_id", "equipment_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    equipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    columns_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    time_range_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    time_range_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="uploaded")
    quality_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_origin: Mapped[str] = mapped_column(String(32), nullable=False, default="user_uploaded")
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    results: Mapped[list["AnalysisResult"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
        order_by="AnalysisResult.created_at.desc()",
    )


class AnalysisResult(Base):
    __tablename__ = "analysis_results"
    __table_args__ = (Index("idx_analysis_results_dataset", "sensor_dataset_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    sensor_dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sensor_datasets.id", ondelete="CASCADE"), nullable=False
    )
    equipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False
    )
    method: Mapped[str] = mapped_column(String(64), nullable=False)
    summary_stats: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    anomalies: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    anomaly_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fault_predictions: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    trend_observations: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    is_experimental: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    execution_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    dataset: Mapped[SensorDataset] = relationship(back_populates="results")
