"""AI Observability, token cost, fallback rate, and HITL intervention API."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgContext, require_roles
from app.core.rbac import RoleCode
from app.db.session import get_db_session
from app.models.agents import AgentExecution, Approval

router = APIRouter(prefix="/evaluations", tags=["AI Observability & Evaluations"])


@router.get("/summary", summary="Aggregate AI execution telemetry, cost, and HITL metrics")
async def get_evaluation_summary(
    ctx: OrgContext = Depends(
        require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER, RoleCode.PLANT_MANAGER)
    ),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    org_id = ctx.organization.id

    totals = (
        await db.execute(
            select(
                func.count(AgentExecution.id),
                func.coalesce(func.avg(AgentExecution.latency_ms), 0),
                func.coalesce(func.sum(AgentExecution.input_tokens), 0),
                func.coalesce(func.sum(AgentExecution.output_tokens), 0),
                func.coalesce(func.sum(AgentExecution.estimated_cost_usd), 0),
                func.count(AgentExecution.id).filter(AgentExecution.fallback_used.is_(True)),
            ).where(AgentExecution.organization_id == org_id)
        )
    ).one()

    total_runs = int(totals[0])
    avg_latency_ms = round(float(totals[1]), 1)
    input_tokens = int(totals[2])
    output_tokens = int(totals[3])
    estimated_cost = round(float(totals[4]), 6)
    fallback_count = int(totals[5])

    status_rows = (
        await db.execute(
            select(AgentExecution.status, func.count(AgentExecution.id))
            .where(AgentExecution.organization_id == org_id)
            .group_by(AgentExecution.status)
        )
    ).all()

    total_approvals = int(
        (
            await db.execute(
                select(func.count(Approval.id)).where(Approval.organization_id == org_id)
            )
        ).scalar_one()
    )
    rejected_approvals = int(
        (
            await db.execute(
                select(func.count(Approval.id)).where(
                    Approval.organization_id == org_id, Approval.status == "rejected"
                )
            )
        ).scalar_one()
    )

    return {
        "total_runs": total_runs,
        "avg_latency_ms": avg_latency_ms,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "estimated_cost_usd": estimated_cost,
        "fallback_count": fallback_count,
        "fallback_rate_pct": round((fallback_count / total_runs) * 100, 1) if total_runs else 0.0,
        "total_approvals": total_approvals,
        "human_rejection_rate_pct": (
            round((rejected_approvals / total_approvals) * 100, 1) if total_approvals else 0.0
        ),
        "runs_by_status": {str(st): int(cnt) for st, cnt in status_rows},
    }
