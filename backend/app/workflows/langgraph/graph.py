"""Compiled 9-node stateful LangGraph investigation workflow with HITL interrupt().

Nodes:
  supervisor -> (clarify | retrieval | sensor_analysis)
  retrieval -> sensor_analysis (if dataset present) | diagnostic
  sensor_analysis -> diagnostic
  diagnostic -> evidence_verifier
  evidence_verifier -> diagnostic (bounded retry <= MAX_VERIFY_RETRIES) | recommendation
  recommendation -> human_approval (if proposed write actions) | persist_result
  human_approval (interrupt()) -> action_executor (approved) | persist_result (rejected)
  action_executor (idempotent tool execution) -> persist_result
  persist_result -> END
"""

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.tools.registry import (
    ToolContext,
    authorize_and_validate_tool,
    compute_idempotency_key,
)
from app.workflows.langgraph.state import (
    MAX_GRAPH_STEPS,
    MAX_VERIFY_RETRIES,
    InvestigationState,
)


@dataclass
class InvestigationDeps:
    """Injectable hooks allowing real RAG/sensor/LLM services or deterministic test doubles."""

    retrieve_fn: Callable[[InvestigationState], Awaitable[list[dict[str, Any]]]] | None = None
    analyze_sensor_fn: (
        Callable[[InvestigationState], Awaitable[dict[str, Any] | None]] | None
    ) = None
    diagnose_fn: Callable[[InvestigationState], Awaitable[dict[str, Any]]] | None = None
    verify_fn: Callable[[InvestigationState], Awaitable[dict[str, Any]]] | None = None
    execute_action_fn: (
        Callable[[dict[str, Any], InvestigationState], Awaitable[dict[str, Any]]] | None
    ) = None
    executed_keys_store: set[str] = field(default_factory=set)


def _trace(
    state: InvestigationState, node: str, started: float, detail: str
) -> list[dict[str, Any]]:
    ms = round((time.perf_counter() - started) * 1000, 1)
    entries = list(state.get("node_trace") or [])
    entries.append({"node": node, "duration_ms": ms, "detail": detail, "status": "ok"})
    return entries


def _classify_intent(state: InvestigationState) -> str:
    q = (state.get("user_query") or "").strip().lower()
    if len(q) < 4:
        return "clarify"
    if state.get("sensor_dataset_id"):
        return "full_investigation"
    if any(
        w in q for w in ("vibration", "anomaly", "sensor", "temperature", "investigate", "fault")
    ):
        return "full_investigation"
    if "report" in q:
        return "incident_report"
    return "qa_manual"


def build_investigation_graph(
    *,
    checkpointer: BaseCheckpointSaver[Any],
    deps: InvestigationDeps | None = None,
):
    """Compile and return the stateful 9-node OpsPilot LangGraph workflow."""
    runtime = deps or InvestigationDeps()

    async def supervisor_node(state: InvestigationState) -> dict[str, Any]:
        t0 = time.perf_counter()
        intent = _classify_intent(state)
        steps = int(state.get("step_count", 0)) + 1
        return {
            "intent": intent,
            "step_count": steps,
            "final_status": "needs_clarification" if intent == "clarify" else "running",
            "node_trace": _trace(state, "supervisor", t0, f"intent={intent}"),
        }

    async def retrieval_node(state: InvestigationState) -> dict[str, Any]:
        t0 = time.perf_counter()
        chunks: list[dict[str, Any]] = []
        errors = list(state.get("errors") or [])
        if runtime.retrieve_fn is not None:
            try:
                chunks = await runtime.retrieve_fn(state)
            except Exception as exc:
                errors.append({"node": "retrieval", "error": f"{type(exc).__name__}: {exc}"})
        return {
            "retrieved_chunks": chunks,
            "errors": errors,
            "step_count": int(state.get("step_count", 0)) + 1,
            "node_trace": _trace(state, "retrieval", t0, f"chunks={len(chunks)}"),
        }

    async def sensor_analysis_node(state: InvestigationState) -> dict[str, Any]:
        t0 = time.perf_counter()
        analysis: dict[str, Any] | None = None
        errors = list(state.get("errors") or [])
        if runtime.analyze_sensor_fn is not None and state.get("sensor_dataset_id"):
            try:
                analysis = await runtime.analyze_sensor_fn(state)
            except Exception as exc:
                errors.append({"node": "sensor_analysis", "error": f"{type(exc).__name__}: {exc}"})
        detail = (
            f"anomalies={analysis.get('anomaly_count', 0)}"
            if analysis
            else "no dataset attached"
        )
        return {
            "sensor_analysis": analysis,
            "errors": errors,
            "step_count": int(state.get("step_count", 0)) + 1,
            "node_trace": _trace(state, "sensor_analysis", t0, detail),
        }

    async def diagnostic_node(state: InvestigationState) -> dict[str, Any]:
        t0 = time.perf_counter()
        if runtime.diagnose_fn is not None:
            diag = await runtime.diagnose_fn(state)
        else:
            chunks = state.get("retrieved_chunks") or []
            sensor = state.get("sensor_analysis")
            citation_ids = [str(c.get("citation_id")) for c in chunks if c.get("citation_id")]
            hypotheses: list[str] = []
            missing: list[str] = []
            if sensor and sensor.get("anomaly_count", 0) > 0:
                hypotheses.append(
                    f"Sensor dataset flagged {sensor['anomaly_count']} anomalous reading(s) "
                    "requiring mechanical inspection."
                )
            else:
                missing.append("Upload equipment sensor CSV for quantitative anomaly verification.")
            if not chunks:
                missing.append("No indexed manual excerpts matched this query.")
            else:
                hypotheses.append(
                    f"Cross-reference {len(chunks)} retrieved technical source(s) before repair."
                )
            diag = {
                "summary": (
                    f"Synthesized {len(chunks)} technical source(s) "
                    f"and {'sensor analysis' if sensor else 'no sensor dataset'}."
                ),
                "hypotheses": hypotheses,
                "supporting_citations": citation_ids,
                "missing_information": missing,
            }
        return {
            "diagnostic_result": diag,
            "step_count": int(state.get("step_count", 0)) + 1,
            "node_trace": _trace(state, "diagnostic", t0, "diagnostic synthesized"),
        }

    async def evidence_verifier_node(state: InvestigationState) -> dict[str, Any]:
        t0 = time.perf_counter()
        attempts = int(state.get("verification_attempts", 0)) + 1
        if runtime.verify_fn is not None:
            report = await runtime.verify_fn(state)
        else:
            diag = state.get("diagnostic_result") or {}
            chunks = state.get("retrieved_chunks") or []
            valid_ids = {str(c.get("citation_id")) for c in chunks if c.get("citation_id")}
            claimed_ids = {str(x) for x in diag.get("supporting_citations") or []}
            unsupported = sorted(claimed_ids - valid_ids)
            has_evidence = bool(chunks or state.get("sensor_analysis"))
            report = {
                "verified": len(unsupported) == 0,
                "unsupported_citations": unsupported,
                "has_evidence": has_evidence,
                "attempt": attempts,
            }
        return {
            "verification_report": report,
            "verification_attempts": attempts,
            "step_count": int(state.get("step_count", 0)) + 1,
            "node_trace": _trace(
                state,
                "evidence_verifier",
                t0,
                f"verified={report.get('verified')} attempt={attempts}",
            ),
        }

    async def recommendation_node(state: InvestigationState) -> dict[str, Any]:
        t0 = time.perf_counter()
        diag = state.get("diagnostic_result") or {}
        ver = state.get("verification_report") or {}
        sensor = state.get("sensor_analysis") or {}
        anomaly_count = int(sensor.get("anomaly_count", 0) or 0)
        severity = "high" if anomaly_count >= 5 else "medium" if anomaly_count > 0 else "low"
        confidence = (
            "medium"
            if ver.get("has_evidence") and ver.get("verified")
            else "low"
        )
        eq_label = state.get("equipment_label") or state.get("equipment_id") or "Target asset"

        proposed: list[dict[str, Any]] = []
        if state.get("propose_work_order", True):
            thread_id = state.get("thread_id", "thread")
            approval_id = state.get("approval_id") or "pending"
            proposed.append(
                {
                    "action_type": "create_work_order",
                    "idempotency_key": compute_idempotency_key(
                        thread_id=thread_id,
                        approval_id=approval_id,
                        action_index=0,
                        action_type="create_work_order",
                    ),
                    "equipment_id": state.get("equipment_id"),
                    "title": f"Inspect {eq_label}: {(state.get('user_query') or '')[:60]}",
                    "description": str(diag.get("summary", state.get("user_query", ""))),
                    "priority": severity,
                }
            )

        rec = {
            "incident_summary": str(diag.get("summary", "")),
            "potential_causes": diag.get("hypotheses", []),
            "severity": severity,
            "recommended_steps": [
                "Verify machine lockout/tagout (LOTO) prior to physical inspection.",
                "Cross-check findings against OEM manual citations before replacing parts.",
            ],
            "missing_information": diag.get("missing_information", []),
            "confidence": confidence,
            "confidence_basis": (
                "Grounded in retrieved evidence and verified citations."
                if confidence == "medium"
                else "Limited evidence or unresolved verification gaps; human review required."
            ),
            "manual_references": diag.get("supporting_citations", []),
        }
        return {
            "recommendation": rec,
            "proposed_actions": proposed,
            "step_count": int(state.get("step_count", 0)) + 1,
            "node_trace": _trace(
                state, "recommendation", t0, f"severity={severity} proposed={len(proposed)}"
            ),
        }

    async def human_approval_node(state: InvestigationState) -> dict[str, Any]:
        t0 = time.perf_counter()
        # Durable HITL pause: execution resumes only when API passes Command(resume=...)
        decision_payload = interrupt(
            {
                "approval_id": state.get("approval_id"),
                "proposed_actions": state.get("proposed_actions") or [],
                "recommendation": state.get("recommendation"),
            }
        )
        decision = str(decision_payload.get("decision", "rejected"))
        edits = decision_payload.get("edits")
        actor_id = decision_payload.get("actor_id")
        note = decision_payload.get("note")
        return {
            "approval_decision": decision,  # type: ignore[typeddict-item]
            "approval_edits": edits if isinstance(edits, dict) else None,
            "approval_actor_id": str(actor_id) if actor_id else None,
            "approval_note": str(note) if note else None,
            "step_count": int(state.get("step_count", 0)) + 1,
            "node_trace": _trace(state, "human_approval", t0, f"decision={decision}"),
        }

    async def action_executor_node(state: InvestigationState) -> dict[str, Any]:
        t0 = time.perf_counter()
        actions = list(state.get("proposed_actions") or [])
        edits = state.get("approval_edits") or {}
        executed = list(state.get("executed_actions") or [])
        seen_keys = set(state.get("executed_idempotency_keys") or [])
        errors = list(state.get("errors") or [])

        ctx = ToolContext(
            organization_id=state["organization_id"],
            user_id=state.get("approval_actor_id") or state["user_id"],
            role_code=state["user_role"],
            human_approved=state.get("approval_decision") in {"approved", "approved_with_edits"},
            approval_id=state.get("approval_id"),
        )

        for idx, action in enumerate(actions):
            idem_key = str(action.get("idempotency_key", ""))
            # Idempotency guard: never repeat an already-executed business action
            if idem_key in seen_keys or idem_key in runtime.executed_keys_store:
                executed.append(
                    {
                        "action_index": idx,
                        "idempotency_key": idem_key,
                        "status": "skipped_duplicate",
                    }
                )
                continue

            merged_input = {
                "equipment_id": action.get("equipment_id"),
                "title": edits.get("title", action.get("title", "")),
                "description": edits.get("description", action.get("description", "")),
                "priority": edits.get("priority", action.get("priority", "medium")),
                "idempotency_key": idem_key,
            }
            try:
                authorize_and_validate_tool(action["action_type"], merged_input, ctx)
                if runtime.execute_action_fn is not None:
                    result = await runtime.execute_action_fn(merged_input, state)
                else:
                    result = {
                        "action_type": action["action_type"],
                        "status": "queued_for_execution",
                        "payload": merged_input,
                    }
                seen_keys.add(idem_key)
                runtime.executed_keys_store.add(idem_key)
                executed.append(
                    {
                        "action_index": idx,
                        "idempotency_key": idem_key,
                        "status": "executed",
                        "result": result,
                    }
                )
            except Exception as exc:
                errors.append({"node": "action_executor", "error": f"{type(exc).__name__}: {exc}"})

        return {
            "executed_actions": executed,
            "executed_idempotency_keys": sorted(seen_keys),
            "errors": errors,
            "step_count": int(state.get("step_count", 0)) + 1,
            "node_trace": _trace(state, "action_executor", t0, f"executed={len(executed)}"),
        }

    async def persist_result_node(state: InvestigationState) -> dict[str, Any]:
        t0 = time.perf_counter()
        decision = state.get("approval_decision")
        if state.get("final_status") == "needs_clarification":
            final = "needs_clarification"
        elif decision == "rejected":
            final = "rejected"
        else:
            final = "completed"
        return {
            "final_status": final,
            "step_count": int(state.get("step_count", 0)) + 1,
            "node_trace": _trace(state, "persist_result", t0, f"status={final}"),
        }

    # --- Routing edges ---
    def route_after_supervisor(state: InvestigationState) -> str:
        if state.get("intent") == "clarify":
            return "persist_result"
        return "retrieval"

    def route_after_verifier(state: InvestigationState) -> str:
        ver = state.get("verification_report") or {}
        attempts = int(state.get("verification_attempts", 0))
        steps = int(state.get("step_count", 0))
        if (
            not ver.get("verified", True)
            and attempts < MAX_VERIFY_RETRIES
            and steps < MAX_GRAPH_STEPS - 3
        ):
            return "diagnostic"
        return "recommendation"

    def route_after_recommendation(state: InvestigationState) -> str:
        if state.get("proposed_actions"):
            return "human_approval"
        return "persist_result"

    def route_after_approval(state: InvestigationState) -> str:
        if state.get("approval_decision") in {"approved", "approved_with_edits"}:
            return "action_executor"
        return "persist_result"

    # --- Graph assembly ---
    builder = StateGraph(InvestigationState)
    builder.add_node("supervisor", supervisor_node)
    builder.add_node("retrieval", retrieval_node)
    builder.add_node("sensor_analysis", sensor_analysis_node)
    builder.add_node("diagnostic", diagnostic_node)
    builder.add_node("evidence_verifier", evidence_verifier_node)
    builder.add_node("recommendation", recommendation_node)
    builder.add_node("human_approval", human_approval_node)
    builder.add_node("action_executor", action_executor_node)
    builder.add_node("persist_result", persist_result_node)

    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        {"retrieval": "retrieval", "persist_result": "persist_result"},
    )
    builder.add_edge("retrieval", "sensor_analysis")
    builder.add_edge("sensor_analysis", "diagnostic")
    builder.add_edge("diagnostic", "evidence_verifier")
    builder.add_conditional_edges(
        "evidence_verifier",
        route_after_verifier,
        {"diagnostic": "diagnostic", "recommendation": "recommendation"},
    )
    builder.add_conditional_edges(
        "recommendation",
        route_after_recommendation,
        {"human_approval": "human_approval", "persist_result": "persist_result"},
    )
    builder.add_conditional_edges(
        "human_approval",
        route_after_approval,
        {"action_executor": "action_executor", "persist_result": "persist_result"},
    )
    builder.add_edge("action_executor", "persist_result")
    builder.add_edge("persist_result", END)

    return builder.compile(checkpointer=checkpointer)
