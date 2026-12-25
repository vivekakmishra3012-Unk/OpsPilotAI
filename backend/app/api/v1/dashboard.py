"""Live Operational Dashboard endpoints computed from real PostgreSQL aggregates."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgContext, get_org_context
from app.db.session import get_db_session
from app.models.documents import Document
from app.models.equipment import Equipment, EquipmentSensor
from app.models.identity import AuditLog, OrganizationMember
from app.models.operations import Incident, WorkOrder
from app.schemas.dashboard import (
    CategoryCount,
    DashboardActivityItem,
    DashboardSummaryResponse,
    StatusCount,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    summary="Live organization KPI summary computed via SQL aggregates",
)
async def get_dashboard_summary(
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> DashboardSummaryResponse:
    org_id = ctx.organization.id

    status_rows = (
        await db.execute(
            select(Equipment.status, func.count(Equipment.id))
            .where(Equipment.organization_id == org_id)
            .group_by(Equipment.status)
        )
    ).all()
    counts_by_status = {str(st): int(cnt) for st, cnt in status_rows}

    category_rows = (
        await db.execute(
            select(Equipment.category, func.count(Equipment.id))
            .where(Equipment.organization_id == org_id, Equipment.archived_at.is_(None))
            .group_by(Equipment.category)
            .order_by(func.count(Equipment.id).desc())
        )
    ).all()

    total_sensors = int(
        (
            await db.execute(
                select(func.count(EquipmentSensor.id)).where(
                    EquipmentSensor.organization_id == org_id
                )
            )
        ).scalar_one()
    )

    active_members = int(
        (
            await db.execute(
                select(func.count(OrganizationMember.id)).where(
                    OrganizationMember.organization_id == org_id,
                    OrganizationMember.is_active.is_(True),
                )
            )
        ).scalar_one()
    )

    healthy = counts_by_status.get("healthy", 0)
    attention = counts_by_status.get("attention", 0)
    critical = counts_by_status.get("critical", 0)
    maintenance = counts_by_status.get("maintenance", 0)
    archived = counts_by_status.get("archived", 0)
    total_active = healthy + attention + critical + maintenance

    indexed_docs = int(
        (
            await db.execute(
                select(func.count(Document.id)).where(
                    Document.organization_id == org_id, Document.deleted_at.is_(None)
                )
            )
        ).scalar_one()
    )
    open_incidents = int(
        (
            await db.execute(
                select(func.count(Incident.id)).where(
                    Incident.organization_id == org_id,
                    Incident.status.not_in(("resolved", "closed")),
                )
            )
        ).scalar_one()
    )
    critical_incidents = int(
        (
            await db.execute(
                select(func.count(Incident.id)).where(
                    Incident.organization_id == org_id,
                    Incident.severity == "critical",
                    Incident.status.not_in(("resolved", "closed")),
                )
            )
        ).scalar_one()
    )
    open_wos = int(
        (
            await db.execute(
                select(func.count(WorkOrder.id)).where(
                    WorkOrder.organization_id == org_id,
                    WorkOrder.status.not_in(("completed", "cancelled")),
                )
            )
        ).scalar_one()
    )
    completed_wos = int(
        (
            await db.execute(
                select(func.count(WorkOrder.id)).where(
                    WorkOrder.organization_id == org_id, WorkOrder.status == "completed"
                )
            )
        ).scalar_one()
    )

    return DashboardSummaryResponse(
        organization_id=org_id,
        organization_name=ctx.organization.name,
        total_equipment=total_active,
        healthy_equipment=healthy,
        attention_equipment=attention,
        critical_equipment=critical,
        maintenance_equipment=maintenance,
        archived_equipment=archived,
        total_sensors=total_sensors,
        active_members=active_members,
        by_status=[
            StatusCount(status=s, count=counts_by_status.get(s, 0))
            for s in ("healthy", "attention", "critical", "maintenance")
        ],
        by_category=[
            CategoryCount(category=str(cat), count=int(cnt)) for cat, cnt in category_rows
        ],
        open_incidents=open_incidents,
        critical_incidents=critical_incidents,
        open_work_orders=open_wos,
        completed_work_orders=completed_wos,
        indexed_documents=indexed_docs,
        generated_at=datetime.now(UTC),
    )


@router.get(
    "/activity",
    response_model=list[DashboardActivityItem],
    summary="Recent organization operational & audit activity",
)
async def get_dashboard_activity(
    limit: int = Query(default=20, ge=1, le=50),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> list[DashboardActivityItem]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.organization_id == ctx.organization.id)
        .order_by(desc(AuditLog.created_at))
        .limit(limit)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [
        DashboardActivityItem(
            id=r.id,
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            actor_user_id=r.actor_user_id,
            request_id=r.request_id,
            metadata=r.meta,
            created_at=r.created_at,
        )
        for r in rows
    ]
