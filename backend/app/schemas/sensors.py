"""Pydantic v2 schemas for sensor datasets, analytics results, and chart series."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AnomalyMethod = Literal["composite", "zscore", "iqr", "isolation_forest"]


class SensorDatasetResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    equipment_id: uuid.UUID
    name: str
    row_count: int | None
    columns_schema: dict[str, Any]
    time_range_start: datetime | None
    time_range_end: datetime | None
    status: str
    quality_report: dict[str, Any] | None
    error_message: str | None
    data_origin: str
    latest_anomaly_count: int | None = None
    created_at: datetime


class AnalyzeDatasetRequest(BaseModel):
    method: AnomalyMethod = "composite"
    zscore_threshold: float = Field(default=3.0, ge=1.5, le=6.0)


class AnalysisResultResponse(BaseModel):
    id: uuid.UUID
    sensor_dataset_id: uuid.UUID
    equipment_id: uuid.UUID
    method: str
    summary_stats: dict[str, Any]
    anomalies: list[dict[str, Any]]
    anomaly_count: int
    fault_predictions: list[dict[str, Any]] | None
    trend_observations: list[str] | None
    is_experimental: bool
    execution_ms: int | None
    created_at: datetime


class SensorSeriesPoint(BaseModel):
    timestamp: str
    value: float | None
    is_anomaly: bool


class SensorSeriesResponse(BaseModel):
    dataset_id: uuid.UUID
    sensor: str
    points: list[SensorSeriesPoint]
