"""LangGraph investigation orchestration and HITL approval queue REST endpoints."""

import time
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import OrgContext, get_org_context, require_roles
from app.core.rbac import RoleCode
from app.db.session import get_db_session
from app.models.agents import AgentExecution, Approval
from app.models.equipment import Equipment
from app.models.sensors import AnalysisResult, SensorDataset
from app.schemas.investigations import (
    ApprovalDecisionRequest,
    ApprovalResponse,
    InvestigationResponse,
    InvestigationStartRequest,
)
from app.services.auth import write_audit_log
from app.services.documents import hybrid_search
from app.services.operations import create_work_order_idempotent
from app.workflows.langgraph import InvestigationDeps, build_investigation_graph

router = APIRouter(tags=["Investigations & Approvals"])

# NOTE: In production multi-replica deployments, swap MemorySaver for AsyncPostgresSaver.
_SESSION_CHECKPOINTER = MemorySaver()


def _to_inv_response(exec_row: AgentExecution) -> InvestigationResponse:
    pending = next((a.id for a in exec_row.approvals if a.status == "pending"), None)
    return InvestigationResponse(
        id=exec_row.id,
        organization_id=exec_row.organization_id,
        equipment_id=exec_row.equipment_id,
        thread_id=exec_row.thread_id,
        workflow_type=exec_row.workflow_type,
        status=exec_row.status,
        user_query=exec_row.user_query,
        prompt_version=exec_row.prompt_version,
        model_provider=exec_row.model_provider,
        model_name=exec_row.model_name,
        fallback_used=exec_row.fallback_used,
        latency_ms=exec_row.latency_ms,
        node_trace=list(exec_row.node_trace or []),
        result_snapshot=exec_row.result_snapshot,
        pending_approval_id=pending,
        error_message=exec_row.error_message,
        started_at=exec_row.started_at,
        completed_at=exec_row.completed_at,
    )


def _to_approval_response(row: Approval) -> ApprovalResponse:
    return ApprovalResponse(
        id=row.id,
        organization_id=row.organization_id,
        agent_execution_id=row.agent_execution_id,
        action_type=row.action_type,
        proposed_payload=row.proposed_payload,
        final_payload=row.final_payload,
        status=row.status,
        decided_by=row.decided_by,
        decision_note=row.decision_note,
        decided_at=row.decided_at,
        created_at=row.created_at,
    )


@router.post(
    "/investigations",
    response_model=InvestigationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a stateful LangGraph investigation",
)
async def start_investigation(
    body: InvestigationStartRequest,
    ctx: OrgContext = Depends(
        require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER, RoleCode.PLANT_MANAGER)
    ),
    db: AsyncSession = Depends(get_db_session),
) -> InvestigationResponse:
    eq_label: str | None = None
    if body.equipment_id is not None:
        eq = (
            await db.execute(
                select(Equipment).where(
                    Equipment.id == body.equipment_id,
                    Equipment.organization_id == ctx.organization.id,
                )
            )
        ).scalar_one_or_none()
        if eq is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found."
            )
        eq_label = f"{eq.equipment_code} — {eq.name}"

    exec_id = uuid.uuid4()
    approval_id = uuid.uuid4()
    thread_id = f"org-{ctx.organization.id.hex[:8]}-inv-{exec_id.hex[:12]}"

    async def _retrieve(state: dict[str, object]) -> list[dict[str, object]]:
        res = await hybrid_search(
            db,
            organization_id=ctx.organization.id,
            query=str(state.get("user_query", "")),
            equipment_id=body.equipment_id,
            top_k=5,
            mode="hybrid",
        )
        return [h.model_dump() for h in res.hits]

    async def _analyze_sensor(_state: dict[str, object]) -> dict[str, object] | None:
        if body.sensor_dataset_id is None:
            return None
        row = (
            await db.execute(
                select(AnalysisResult)
                .join(SensorDataset, AnalysisResult.sensor_dataset_id == SensorDataset.id)
                .where(
                    AnalysisResult.sensor_dataset_id == body.sensor_dataset_id,
                    SensorDataset.organization_id == ctx.organization.id,
                )
                .order_by(desc(AnalysisResult.created_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        return {
            "method": row.method,
            "anomaly_count": row.anomaly_count,
            "fault_predictions": row.fault_predictions or [],
            "trend_observations": row.trend_observations or [],
        }

    graph = build_investigation_graph(
        checkpointer=_SESSION_CHECKPOINTER,
        deps=InvestigationDeps(retrieve_fn=_retrieve, analyze_sensor_fn=_analyze_sensor),
    )

    t0 = time.perf_counter()
    config = {"configurable": {"thread_id": thread_id}}
    result = await graph.ainvoke(
        {
            "organization_id": str(ctx.organization.id),
            "user_id": str(ctx.user.id),
            "user_role": ctx.role_code,
            "thread_id": thread_id,
            "investigation_id": str(exec_id),
            "user_query": body.query.strip(),
            "equipment_id": str(body.equipment_id) if body.equipment_id else None,
            "equipment_label": eq_label,
            "sensor_dataset_id": str(body.sensor_dataset_id) if body.sensor_dataset_id else None,
            "propose_work_order": body.propose_work_order,
            "approval_id": str(approval_id),
            "step_count": 0,
            "verification_attempts": 0,
            "node_trace": [],
            "errors": [],
        },
        config=config,
    )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    interrupted = bool(result.get("__interrupt__"))
    exec_status = (
        "awaiting_approval" if interrupted else str(result.get("final_status", "completed"))
    )

    exec_row = AgentExecution(
        id=exec_id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        equipment_id=body.equipment_id,
        thread_id=thread_id,
        workflow_type="full_investigation",
        status=exec_status,
        user_query=body.query.strip(),
        latency_ms=elapsed_ms,
        node_trace=list(result.get("node_trace") or []),
        result_snapshot={
            "recommendation": result.get("recommendation"),
            "diagnostic_result": result.get("diagnostic_result"),
            "verification_report": result.get("verification_report"),
            "proposed_actions": result.get("proposed_actions") or [],
            "executed_actions": result.get("executed_actions") or [],
            "errors": result.get("errors") or [],
        },
        completed_at=None if interrupted else datetime.now(UTC),
    )
    db.add(exec_row)
    await db.flush()

    if interrupted and (result.get("proposed_actions") or []):
        first_action = (result.get("proposed_actions") or [])[0]
        db.add(
            Approval(
                id=approval_id,
                organization_id=ctx.organization.id,
                agent_execution_id=exec_row.id,
                action_type=str(first_action.get("action_type", "create_work_order")),
                proposed_payload=first_action,
                status="pending",
            )
        )

    await write_audit_log(
        db,
        action="investigation.started",
        entity_type="agent_execution",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=exec_row.id,
        metadata={"status": exec_status, "thread_id": thread_id},
    )
    await db.commit()

    reloaded = (
        await db.execute(
            select(AgentExecution)
            .options(selectinload(AgentExecution.approvals))
            .where(AgentExecution.id == exec_row.id)
        )
    ).scalar_one()
    return _to_inv_response(reloaded)


@router.get(
    "/investigations",
    response_model=list[InvestigationResponse],
    summary="List organization investigations",
)
async def list_investigations(
    limit: int = Query(default=30, ge=1, le=100),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> list[InvestigationResponse]:
    stmt = (
        select(AgentExecution)
        .options(selectinload(AgentExecution.approvals))
        .where(AgentExecution.organization_id == ctx.organization.id)
        .order_by(desc(AgentExecution.started_at))
        .limit(limit)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [_to_inv_response(r) for r in rows]


@router.get(
    "/investigations/{investigation_id}",
    response_model=InvestigationResponse,
    summary="Get investigation trace and recommendation",
)
async def get_investigation(
    investigation_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> InvestigationResponse:
    row = (
        await db.execute(
            select(AgentExecution)
            .options(selectinload(AgentExecution.approvals))
            .where(
                AgentExecution.id == investigation_id,
                AgentExecution.organization_id == ctx.organization.id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found."
        )
    return _to_inv_response(row)


@router.get(
    "/approvals",
    response_model=list[ApprovalResponse],
    summary="List HITL approval queue (non-technician roles)",
)
async def list_approvals(
    status_filter: str | None = Query(default=None, alias="status"),
    ctx: OrgContext = Depends(
        require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER, RoleCode.PLANT_MANAGER)
    ),
    db: AsyncSession = Depends(get_db_session),
) -> list[ApprovalResponse]:
    stmt = (
        select(Approval)
        .where(Approval.organization_id == ctx.organization.id)
        .order_by(desc(Approval.created_at))
        .limit(50)
    )
    if status_filter:
        stmt = stmt.where(Approval.status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    return [_to_approval_response(r) for r in rows]


@router.post(
    "/approvals/{approval_id}/decision",
    response_model=ApprovalResponse,
    summary="Approve, edit-approve, or reject an AI-proposed action and resume LangGraph",
)
async def decide_approval(
    approval_id: uuid.UUID,
    body: ApprovalDecisionRequest,
    ctx: OrgContext = Depends(
        require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER, RoleCode.PLANT_MANAGER)
    ),
    db: AsyncSession = Depends(get_db_session),
) -> ApprovalResponse:
    # Row-level lock prevents concurrent double-approval race conditions
    approval = (
        await db.execute(
            select(Approval)
            .options(selectinload(Approval.agent_execution))
            .where(
                Approval.id == approval_id,
                Approval.organization_id == ctx.organization.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found.")
    if approval.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval already resolved with status '{approval.status}'.",
        )

    exec_row = approval.agent_execution

    async def _execute_real_wo(
        payload: dict[str, object], _state: dict[str, object]
    ) -> dict[str, object]:
        eq_uuid = uuid.UUID(str(payload["equipment_id"])) if payload.get("equipment_id") else None
        wo, created = await create_work_order_idempotent(
            db,
            organization_id=ctx.organization.id,
            created_by=ctx.user.id,
            equipment_id=eq_uuid,
            title=str(payload.get("title", "AI-Proposed Maintenance Inspection")),
            description=str(payload.get("description", "")),
            priority=str(payload.get("priority", "medium")),
            idempotency_key=str(payload["idempotency_key"]),
            ai_generated=True,
        )
        return {
            "work_order_id": str(wo.id),
            "work_order_code": wo.work_order_code,
            "created": created,
        }

    graph = build_investigation_graph(
        checkpointer=_SESSION_CHECKPOINTER,
        deps=InvestigationDeps(execute_action_fn=_execute_real_wo),
    )
    config = {"configurable": {"thread_id": exec_row.thread_id}}

    checkpoint = await graph.aget_state(config)
    if checkpoint.next:
        resumed = await graph.ainvoke(
            Command(
                resume={
                    "decision": body.decision,
                    "edits": body.edits,
                    "actor_id": str(ctx.user.id),
                    "note": body.note,
                }
            ),
            config=config,
        )
    elif body.decision == "rejected":
        resumed = {"final_status": "rejected"}
    else:
        # MemorySaver loses paused graphs on restart: never record an approval that
        # cannot actually create the work order.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "The paused investigation is no longer in memory (server restarted). "
                "Reject this request and run the investigation again."
            ),
        )

    now = datetime.now(UTC)
    approval.status = body.decision
    approval.decided_by = ctx.user.id
    approval.decision_note = body.note
    approval.decided_at = now
    merged_final = {**approval.proposed_payload, **(body.edits or {})}
    approval.final_payload = merged_final if body.decision != "rejected" else None

    exec_row.status = str(resumed.get("final_status", "completed"))
    exec_row.node_trace = list(resumed.get("node_trace") or exec_row.node_trace)
    exec_row.result_snapshot = {
        **(exec_row.result_snapshot or {}),
        "executed_actions": resumed.get("executed_actions") or [],
        "errors": resumed.get("errors") or [],
    }
    exec_row.completed_at = now

    await write_audit_log(
        db,
        action=f"approval.{body.decision}",
        entity_type="approval",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=approval.id,
        metadata={"thread_id": exec_row.thread_id, "decision": body.decision},
    )
    await db.commit()
    await db.refresh(approval)
    return _to_approval_response(approval)
