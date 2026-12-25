"""Incidents, Work Orders, Notifications, BI Analytics, and CSV Export REST endpoints."""

import csv
import io
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import OrgContext, get_current_user, get_org_context, require_roles
from app.core.rbac import RoleCode
from app.db.session import get_db_session
from app.models.equipment import Equipment
from app.models.identity import OrganizationMember, User
from app.models.operations import (
    Incident,
    Notification,
    WorkOrder,
    WorkOrderAssignment,
)
from app.services.auth import write_audit_log
from app.services.operations import (
    TransitionError,
    generate_code,
    validate_incident_transition,
    validate_work_order_transition,
)

router = APIRouter(tags=["Incidents, Work Orders & Analytics"])

Severity = Literal["low", "medium", "high", "critical"]
IncidentStatus = Literal[
    "open", "investigating", "awaiting_approval", "in_progress", "resolved", "closed"
]
WorkOrderStatus = Literal["pending", "assigned", "in_progress", "completed", "cancelled"]


class IncidentCreate(BaseModel):
    equipment_id: uuid.UUID
    title: str = Field(min_length=2, max_length=300)
    description: str = Field(min_length=4, max_length=4000)
    severity: Severity = "medium"
    downtime_minutes: int = Field(default=0, ge=0)


class IncidentUpdate(BaseModel):
    status: IncidentStatus | None = None
    severity: Severity | None = None
    root_cause: str | None = None
    corrective_action: str | None = None
    downtime_minutes: int | None = Field(default=None, ge=0)


class WorkOrderCreate(BaseModel):
    equipment_id: uuid.UUID | None = None
    incident_id: uuid.UUID | None = None
    title: str = Field(min_length=2, max_length=300)
    description: str = Field(min_length=4, max_length=4000)
    priority: Severity = "medium"
    due_date: datetime | None = None


class WorkOrderUpdate(BaseModel):
    status: WorkOrderStatus | None = None
    priority: Severity | None = None
    work_performed: str | None = None
    actual_root_cause: str | None = None


class AssignTechnicianRequest(BaseModel):
    assignee_id: uuid.UUID


def _inc_dict(r: Incident) -> dict[str, object]:
    return {
        "id": str(r.id),
        "organization_id": str(r.organization_id),
        "equipment_id": str(r.equipment_id),
        "incident_code": r.incident_code,
        "title": r.title,
        "description": r.description,
        "severity": r.severity,
        "status": r.status,
        "root_cause": r.root_cause,
        "corrective_action": r.corrective_action,
        "downtime_minutes": r.downtime_minutes,
        "data_origin": r.data_origin,
        "occurred_at": r.occurred_at.isoformat(),
        "resolved_at": r.resolved_at.isoformat() if r.resolved_at else None,
        "closed_at": r.closed_at.isoformat() if r.closed_at else None,
    }


def _wo_dict(r: WorkOrder) -> dict[str, object]:
    return {
        "id": str(r.id),
        "organization_id": str(r.organization_id),
        "equipment_id": str(r.equipment_id) if r.equipment_id else None,
        "incident_id": str(r.incident_id) if r.incident_id else None,
        "work_order_code": r.work_order_code,
        "title": r.title,
        "description": r.description,
        "priority": r.priority,
        "status": r.status,
        "ai_generated": r.ai_generated,
        "work_performed": r.work_performed,
        "actual_root_cause": r.actual_root_cause,
        "due_date": r.due_date.isoformat() if r.due_date else None,
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "assignee_ids": [str(a.assignee_id) for a in r.assignments if a.is_active],
        "created_at": r.created_at.isoformat(),
    }


# --- Incidents ---
@router.get("/incidents", summary="List organization incidents")
async def list_incidents(
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    severity: Severity | None = Query(default=None),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> list[dict[str, object]]:
    stmt = (
        select(Incident)
        .where(Incident.organization_id == ctx.organization.id)
        .order_by(desc(Incident.occurred_at))
        .limit(100)
    )
    if status_filter:
        stmt = stmt.where(Incident.status == status_filter)
    if severity:
        stmt = stmt.where(Incident.severity == severity)
    return [_inc_dict(r) for r in (await db.execute(stmt)).scalars().all()]


@router.post("/incidents", status_code=status.HTTP_201_CREATED, summary="Create incident")
async def create_incident(
    body: IncidentCreate,
    ctx: OrgContext = Depends(
        require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER, RoleCode.PLANT_MANAGER)
    ),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    eq = (
        await db.execute(
            select(Equipment.id).where(
                Equipment.id == body.equipment_id,
                Equipment.organization_id == ctx.organization.id,
            )
        )
    ).scalar_one_or_none()
    if eq is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")

    inc = Incident(
        organization_id=ctx.organization.id,
        equipment_id=body.equipment_id,
        incident_code=generate_code("INC"),
        title=body.title.strip(),
        description=body.description.strip(),
        severity=body.severity,
        downtime_minutes=body.downtime_minutes,
        created_by=ctx.user.id,
    )
    db.add(inc)
    await db.flush()
    await write_audit_log(
        db,
        action="incident.created",
        entity_type="incident",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=inc.id,
        metadata={"code": inc.incident_code, "severity": inc.severity},
    )
    await db.commit()
    await db.refresh(inc)
    return _inc_dict(inc)


@router.patch("/incidents/{incident_id}", summary="Update incident or transition status")
async def update_incident(
    incident_id: uuid.UUID,
    body: IncidentUpdate,
    ctx: OrgContext = Depends(
        require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER, RoleCode.PLANT_MANAGER)
    ),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    inc = (
        await db.execute(
            select(Incident).where(
                Incident.id == incident_id, Incident.organization_id == ctx.organization.id
            )
        )
    ).scalar_one_or_none()
    if inc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")

    next_root = body.root_cause if body.root_cause is not None else inc.root_cause
    next_action = (
        body.corrective_action if body.corrective_action is not None else inc.corrective_action
    )
    if body.status is not None:
        try:
            validate_incident_transition(
                inc.status, body.status, root_cause=next_root, corrective_action=next_action
            )
        except TransitionError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        inc.status = body.status
        now = datetime.now(UTC)
        if body.status == "resolved":
            inc.resolved_at = now
        elif body.status == "closed":
            inc.closed_at = now

    if body.severity is not None:
        inc.severity = body.severity
    if body.root_cause is not None:
        inc.root_cause = body.root_cause
    if body.corrective_action is not None:
        inc.corrective_action = body.corrective_action
    if body.downtime_minutes is not None:
        inc.downtime_minutes = body.downtime_minutes

    await write_audit_log(
        db,
        action="incident.updated",
        entity_type="incident",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=inc.id,
        metadata={"status": inc.status},
    )
    await db.commit()
    await db.refresh(inc)
    return _inc_dict(inc)


# --- Work Orders ---
@router.get("/work-orders", summary="List work orders (technicians see assigned)")
async def list_work_orders(
    status_filter: WorkOrderStatus | None = Query(default=None, alias="status"),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> list[dict[str, object]]:
    stmt = (
        select(WorkOrder)
        .options(selectinload(WorkOrder.assignments))
        .where(WorkOrder.organization_id == ctx.organization.id)
        .order_by(desc(WorkOrder.created_at))
        .limit(100)
    )
    if status_filter:
        stmt = stmt.where(WorkOrder.status == status_filter)
    if ctx.role_code == RoleCode.MAINTENANCE_TECHNICIAN.value:
        stmt = stmt.join(WorkOrderAssignment).where(
            WorkOrderAssignment.assignee_id == ctx.user.id,
            WorkOrderAssignment.is_active.is_(True),
        )
    return [_wo_dict(r) for r in (await db.execute(stmt)).scalars().unique().all()]


@router.post("/work-orders", status_code=status.HTTP_201_CREATED, summary="Create work order")
async def create_work_order(
    body: WorkOrderCreate,
    ctx: OrgContext = Depends(
        require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER, RoleCode.PLANT_MANAGER)
    ),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    wo = WorkOrder(
        organization_id=ctx.organization.id,
        equipment_id=body.equipment_id,
        incident_id=body.incident_id,
        work_order_code=generate_code("WO"),
        title=body.title.strip(),
        description=body.description.strip(),
        priority=body.priority,
        due_date=body.due_date,
        created_by=ctx.user.id,
    )
    db.add(wo)
    await db.commit()
    reloaded = (
        await db.execute(
            select(WorkOrder)
            .options(selectinload(WorkOrder.assignments))
            .where(WorkOrder.id == wo.id)
        )
    ).scalar_one()
    return _wo_dict(reloaded)


@router.patch("/work-orders/{wo_id}", summary="Update work order progress & actual root cause")
async def update_work_order(
    wo_id: uuid.UUID,
    body: WorkOrderUpdate,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    wo = (
        await db.execute(
            select(WorkOrder)
            .options(selectinload(WorkOrder.assignments))
            .where(WorkOrder.id == wo_id, WorkOrder.organization_id == ctx.organization.id)
        )
    ).scalar_one_or_none()
    if wo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Work order not found.")

    if ctx.role_code == RoleCode.MAINTENANCE_TECHNICIAN.value:
        assigned = any(a.assignee_id == ctx.user.id and a.is_active for a in wo.assignments)
        if not assigned:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Technicians can only update work orders assigned to them.",
            )

    if body.status is not None:
        try:
            validate_work_order_transition(wo.status, body.status)
        except TransitionError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        wo.status = body.status
        if body.status == "completed":
            wo.completed_at = datetime.now(UTC)
    if body.priority is not None and ctx.role_code != RoleCode.MAINTENANCE_TECHNICIAN.value:
        wo.priority = body.priority
    if body.work_performed is not None:
        wo.work_performed = body.work_performed
    if body.actual_root_cause is not None:
        wo.actual_root_cause = body.actual_root_cause

    await db.commit()
    await db.refresh(wo)
    return _wo_dict(wo)


@router.post("/work-orders/{wo_id}/assign", summary="Assign technician to work order")
async def assign_technician(
    wo_id: uuid.UUID,
    body: AssignTechnicianRequest,
    ctx: OrgContext = Depends(
        require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER, RoleCode.PLANT_MANAGER)
    ),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    wo = (
        await db.execute(
            select(WorkOrder)
            .options(selectinload(WorkOrder.assignments))
            .where(WorkOrder.id == wo_id, WorkOrder.organization_id == ctx.organization.id)
        )
    ).scalar_one_or_none()
    if wo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Work order not found.")

    member = (
        await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == ctx.organization.id,
                OrganizationMember.user_id == body.assignee_id,
                OrganizationMember.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignee is not an active member of this organization.",
        )

    existing = next((a for a in wo.assignments if a.assignee_id == body.assignee_id), None)
    if existing:
        existing.is_active = True
    else:
        db.add(
            WorkOrderAssignment(
                organization_id=ctx.organization.id,
                work_order_id=wo.id,
                assignee_id=body.assignee_id,
                assigned_by=ctx.user.id,
            )
        )
    if wo.status == "pending":
        wo.status = "assigned"
    db.add(
        Notification(
            organization_id=ctx.organization.id,
            user_id=body.assignee_id,
            type="wo_assigned",
            title=f"Assigned: {wo.work_order_code}",
            body=wo.title,
            link_path="/work-orders",
        )
    )
    await db.commit()
    reloaded = (
        await db.execute(
            select(WorkOrder)
            .options(selectinload(WorkOrder.assignments))
            .where(WorkOrder.id == wo.id)
        )
    ).scalar_one()
    return _wo_dict(reloaded)


# --- BI Analytics & CSV Export ---
@router.get("/analytics/overview", summary="Live operational BI analytics")
async def analytics_overview(
    ctx: OrgContext = Depends(
        require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER, RoleCode.PLANT_MANAGER)
    ),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    org_id = ctx.organization.id
    downtime = int(
        (
            await db.execute(
                select(func.coalesce(func.sum(Incident.downtime_minutes), 0)).where(
                    Incident.organization_id == org_id
                )
            )
        ).scalar_one()
    )
    inc_sev = (
        await db.execute(
            select(Incident.severity, func.count(Incident.id))
            .where(Incident.organization_id == org_id)
            .group_by(Incident.severity)
        )
    ).all()
    wo_status = (
        await db.execute(
            select(WorkOrder.status, func.count(WorkOrder.id))
            .where(WorkOrder.organization_id == org_id)
            .group_by(WorkOrder.status)
        )
    ).all()
    wo_counts = {str(s): int(c) for s, c in wo_status}
    total_wo = sum(wo_counts.values())
    completed_wo = wo_counts.get("completed", 0)

    return {
        "total_downtime_minutes": downtime,
        "incidents_by_severity": {str(s): int(c) for s, c in inc_sev},
        "work_orders_by_status": wo_counts,
        "completion_rate_pct": round((completed_wo / total_wo) * 100, 1) if total_wo else 0.0,
    }


@router.get("/analytics/export", summary="Export incidents CSV report")
async def export_incidents_csv(
    ctx: OrgContext = Depends(
        require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER, RoleCode.PLANT_MANAGER)
    ),
    db: AsyncSession = Depends(get_db_session),
) -> Response:
    rows = (
        await db.execute(
            select(Incident)
            .where(Incident.organization_id == ctx.organization.id)
            .order_by(desc(Incident.occurred_at))
        )
    ).scalars().all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "incident_code",
            "title",
            "severity",
            "status",
            "downtime_minutes",
            "root_cause",
            "corrective_action",
            "occurred_at",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r.incident_code,
                r.title,
                r.severity,
                r.status,
                r.downtime_minutes,
                r.root_cause or "",
                r.corrective_action or "",
                r.occurred_at.isoformat(),
            ]
        )
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="opspilot_incidents.csv"'},
    )


@router.get("/notifications", summary="List current user notifications")
async def list_notifications(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[dict[str, object]]:
    rows = (
        await db.execute(
            select(Notification)
            .where(Notification.user_id == current_user.id)
            .order_by(desc(Notification.created_at))
            .limit(30)
        )
    ).scalars().all()
    return [
        {
            "id": str(n.id),
            "type": n.type,
            "title": n.title,
            "body": n.body,
            "link_path": n.link_path,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]
