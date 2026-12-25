"""Pydantic schemas for live operational dashboard aggregates and activity feed."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CategoryCount(BaseModel):
    category: str
    count: int


class StatusCount(BaseModel):
    status: str
    count: int


class DashboardActivityItem(BaseModel):
    id: uuid.UUID
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    request_id: str | None
    metadata: dict[str, object]
    created_at: datetime


class DashboardSummaryResponse(BaseModel):
    """Live SQL aggregate counts scoped to the authenticated organization.

    Fields backed by future-phase tables (incidents, work_orders, documents) are
    explicitly nullable so the UI never displays fabricated metrics.
    """

    organization_id: uuid.UUID
    organization_name: str
    total_equipment: int
    healthy_equipment: int
    attention_equipment: int
    critical_equipment: int
    maintenance_equipment: int
    archived_equipment: int
    total_sensors: int
    active_members: int
    by_status: list[StatusCount] = Field(default_factory=list)
    by_category: list[CategoryCount] = Field(default_factory=list)
    # Honest null until Phases 2 & 6 tables land
    open_incidents: int | None = None
    critical_incidents: int | None = None
    open_work_orders: int | None = None
    completed_work_orders: int | None = None
    indexed_documents: int | None = None
    generated_at: datetime
