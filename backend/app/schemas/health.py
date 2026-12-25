"""Pydantic response schemas for system health and runtime overview."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DependencyStatus = Literal["healthy", "unreachable", "degraded"]


class DependencyHealth(BaseModel):
    """Health snapshot for a single infrastructure dependency."""

    name: str
    status: DependencyStatus
    latency_ms: float | None = None
    endpoint_hint: str
    message: str


class HealthResponse(BaseModel):
    """Composite backend + dependency health payload."""

    service: str
    version: str
    environment: str
    status: Literal["ok", "degraded"]
    timestamp: datetime
    request_id: str | None = None
    dependencies: dict[str, DependencyHealth] = Field(default_factory=dict)


class PhaseInfo(BaseModel):
    """Milestone summary exposed honestly by the backend."""

    phase: str
    name: str
    status: Literal["completed", "in_progress", "planned"]
    summary: str


class SystemOverviewResponse(BaseModel):
    """Non-sensitive runtime metadata for the control-room shell."""

    app_name: str
    version: str
    environment: str
    python_version: str
    api_prefix: str
    active_phase: str
    safety_mode: str
    phases: list[PhaseInfo]
