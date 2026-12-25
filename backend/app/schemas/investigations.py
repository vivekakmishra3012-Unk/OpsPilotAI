"""Pydantic schemas for LangGraph investigations and HITL approval decisions."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class InvestigationStartRequest(BaseModel):
    query: str = Field(min_length=4, max_length=2000)
    equipment_id: uuid.UUID | None = None
    sensor_dataset_id: uuid.UUID | None = None
    propose_work_order: bool = True


class NodeTraceItem(BaseModel):
    node: str
    duration_ms: float
    detail: str
    status: str = "ok"


class InvestigationResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    equipment_id: uuid.UUID | None
    thread_id: str
    workflow_type: str
    status: str
    user_query: str
    prompt_version: str | None
    model_provider: str | None
    model_name: str | None
    fallback_used: bool
    latency_ms: int | None
    node_trace: list[dict[str, Any]] = Field(default_factory=list)
    result_snapshot: dict[str, Any] | None = None
    pending_approval_id: uuid.UUID | None = None
    error_message: str | None = None
    started_at: datetime
    completed_at: datetime | None = None


class ApprovalResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    agent_execution_id: uuid.UUID
    action_type: str
    proposed_payload: dict[str, Any]
    final_payload: dict[str, Any] | None = None
    status: str
    decided_by: uuid.UUID | None = None
    decision_note: str | None = None
    decided_at: datetime | None = None
    created_at: datetime


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "approved_with_edits", "rejected"]
    edits: dict[str, Any] | None = None
    note: str | None = Field(default=None, max_length=1000)
