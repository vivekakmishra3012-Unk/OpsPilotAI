"""Unit & security tests for Phase 4 LangGraph workflow, HITL interrupt, idempotency, and tools."""

import uuid

import httpx
import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.core.rbac import RoleCode
from app.main import app
from app.tools.registry import (
    ToolAuthorizationError,
    ToolContext,
    authorize_and_validate_tool,
    compute_idempotency_key,
)
from app.workflows.langgraph import InvestigationDeps, build_investigation_graph


def test_tool_registry_blocks_unapproved_writes_and_unauthorized_roles() -> None:
    idem = compute_idempotency_key(
        thread_id="t1", approval_id="a1", action_index=0, action_type="create_work_order"
    )
    payload = {
        "title": "Inspect bearing",
        "description": "High vibration detected",
        "priority": "high",
        "idempotency_key": idem,
    }

    # Engineer WITHOUT human approval must be blocked
    with pytest.raises(ToolAuthorizationError, match="explicit human approval"):
        authorize_and_validate_tool(
            "create_work_order",
            payload,
            ToolContext("org1", "u1", RoleCode.MAINTENANCE_ENGINEER, human_approved=False),
        )

    # Technician even WITH human_approved flag must be blocked by RBAC
    with pytest.raises(ToolAuthorizationError, match="not authorized"):
        authorize_and_validate_tool(
            "create_work_order",
            payload,
            ToolContext("org1", "u2", RoleCode.MAINTENANCE_TECHNICIAN, human_approved=True),
        )

    # Unknown / machine-control tool must never exist
    with pytest.raises(ToolAuthorizationError, match="Unknown or disallowed"):
        authorize_and_validate_tool(
            "stop_plc_motor",
            {},
            ToolContext("org1", "u1", RoleCode.ORG_ADMIN, human_approved=True),
        )

    # Authorized + approved succeeds
    spec, validated = authorize_and_validate_tool(
        "create_work_order",
        payload,
        ToolContext("org1", "u1", RoleCode.MAINTENANCE_ENGINEER, human_approved=True),
    )
    assert spec.name == "create_work_order"
    assert validated.model_dump()["idempotency_key"] == idem


@pytest.mark.asyncio
async def test_langgraph_interrupt_approve_resume_and_idempotency() -> None:
    executions: list[dict[str, object]] = []

    async def _fake_retrieve(_state):
        return [{"citation_id": "CIT-1", "file_name": "M102.pdf", "content": "Limit 7.1 mm/s"}]

    async def _fake_sensor(_state):
        return {"anomaly_count": 6, "method": "isolation_forest"}

    async def _fake_exec(payload, _state):
        executions.append(payload)
        return {"work_order_id": "WO-TEST-001"}

    graph = build_investigation_graph(
        checkpointer=MemorySaver(),
        deps=InvestigationDeps(
            retrieve_fn=_fake_retrieve,
            analyze_sensor_fn=_fake_sensor,
            execute_action_fn=_fake_exec,
        ),
    )
    cfg = {"configurable": {"thread_id": "thread-approve-1"}}

    # Step 1: Run until HITL interrupt
    paused = await graph.ainvoke(
        {
            "organization_id": "org-1",
            "user_id": "user-eng",
            "user_role": RoleCode.MAINTENANCE_ENGINEER,
            "thread_id": "thread-approve-1",
            "investigation_id": "inv-1",
            "user_query": "Investigate high radial vibration on M-102",
            "equipment_id": "eq-102",
            "equipment_label": "M-102",
            "sensor_dataset_id": "ds-1",
            "propose_work_order": True,
            "approval_id": "app-1",
            "step_count": 0,
            "verification_attempts": 0,
            "node_trace": [],
            "errors": [],
        },
        config=cfg,
    )
    assert "__interrupt__" in paused
    assert len(executions) == 0  # MUST NOT execute before human approval

    # Step 2: Resume with approved_with_edits
    resumed = await graph.ainvoke(
        Command(
            resume={
                "decision": "approved_with_edits",
                "edits": {"priority": "critical"},
                "actor_id": "user-eng",
                "note": "Confirmed elevated vibration on floor gauge.",
            }
        ),
        config=cfg,
    )
    assert resumed["final_status"] == "completed"
    assert len(executions) == 1
    assert executions[0]["priority"] == "critical"
    executed_nodes = [entry["node"] for entry in resumed["node_trace"]]
    assert "human_approval" in executed_nodes
    assert "action_executor" in executed_nodes


@pytest.mark.asyncio
async def test_langgraph_rejection_skips_action_executor() -> None:
    executed = False

    async def _exec(_payload, _state):
        nonlocal executed
        executed = True
        return {}

    graph = build_investigation_graph(
        checkpointer=MemorySaver(),
        deps=InvestigationDeps(execute_action_fn=_exec),
    )
    cfg = {"configurable": {"thread_id": "thread-reject-1"}}
    await graph.ainvoke(
        {
            "organization_id": "org-1",
            "user_id": "user-eng",
            "user_role": RoleCode.MAINTENANCE_ENGINEER,
            "thread_id": "thread-reject-1",
            "investigation_id": "inv-2",
            "user_query": "Check pump vibration trend",
            "propose_work_order": True,
            "approval_id": "app-2",
            "step_count": 0,
            "verification_attempts": 0,
            "node_trace": [],
            "errors": [],
        },
        config=cfg,
    )
    resumed = await graph.ainvoke(
        Command(resume={"decision": "rejected", "actor_id": "user-eng", "note": "False alarm"}),
        config=cfg,
    )
    assert executed is False
    assert resumed["final_status"] == "rejected"


@pytest.mark.asyncio
async def test_verifier_retry_loop_is_bounded() -> None:
    verify_calls = 0

    async def _always_unverified(_state):
        nonlocal verify_calls
        verify_calls += 1
        return {"verified": False, "unsupported_citations": ["CIT-99"], "has_evidence": False}

    graph = build_investigation_graph(
        checkpointer=MemorySaver(),
        deps=InvestigationDeps(verify_fn=_always_unverified),
    )
    res = await graph.ainvoke(
        {
            "organization_id": "org-1",
            "user_id": "user-eng",
            "user_role": RoleCode.MAINTENANCE_ENGINEER,
            "thread_id": "thread-loop-cap",
            "investigation_id": "inv-3",
            "user_query": "Investigate motor heat spike",
            "propose_work_order": False,
            "step_count": 0,
            "verification_attempts": 0,
            "node_trace": [],
            "errors": [],
        },
        config={"configurable": {"thread_id": "thread-loop-cap"}},
    )
    assert verify_calls == 2  # Strictly bounded by MAX_VERIFY_RETRIES
    assert res["final_status"] == "completed"
    assert res["recommendation"]["confidence"] == "low"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/investigations"),
        ("POST", "/api/v1/investigations"),
        ("GET", "/api/v1/approvals"),
        ("POST", f"/api/v1/approvals/{uuid.uuid4()}/decision"),
    ],
)
async def test_investigation_and_approval_routes_require_auth(method: str, path: str) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.request(method, path)
    assert res.status_code == 401
