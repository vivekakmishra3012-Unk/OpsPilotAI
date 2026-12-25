"""Typed LangGraph state definition and hard execution guardrails."""

from typing import Any, Literal, TypedDict

MAX_GRAPH_STEPS = 12
MAX_VERIFY_RETRIES = 2


class InvestigationState(TypedDict, total=False):
    # Immutable tenant & trace context (set by API layer, never editable by LLM)
    organization_id: str
    user_id: str
    user_role: str
    thread_id: str
    investigation_id: str

    # Inputs
    user_query: str
    equipment_id: str | None
    equipment_label: str | None
    sensor_dataset_id: str | None
    propose_work_order: bool

    # Control & bounds
    intent: Literal[
        "qa_manual", "sensor_analysis", "full_investigation", "incident_report", "clarify"
    ]
    step_count: int
    verification_attempts: int

    # Gathered evidence
    retrieved_chunks: list[dict[str, Any]]
    sensor_analysis: dict[str, Any] | None

    # Synthesis & verification
    diagnostic_result: dict[str, Any] | None
    verification_report: dict[str, Any] | None
    recommendation: dict[str, Any] | None
    proposed_actions: list[dict[str, Any]]

    # Human-in-the-loop
    approval_id: str | None
    approval_decision: Literal["approved", "approved_with_edits", "rejected"] | None
    approval_edits: dict[str, Any] | None
    approval_actor_id: str | None
    approval_note: str | None

    # Execution & tracing
    executed_actions: list[dict[str, Any]]
    executed_idempotency_keys: list[str]
    node_trace: list[dict[str, Any]]
    errors: list[dict[str, str]]
    final_status: Literal[
        "running", "needs_clarification", "awaiting_approval", "completed", "rejected", "failed"
    ]
