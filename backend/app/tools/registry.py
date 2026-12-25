"""Controlled Tool Registry separating read-only tools from approval-gated writes.

SECURITY BOUNDARY: Zero autonomous PLC/SCADA or machine-control tools exist here.
Write tools explicitly require human_approved=True AND an authorized role.
"""

import hashlib
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from app.core.rbac import RoleCode


class ToolAccess(StrEnum):
    READ_ONLY = "read_only"
    WRITE_REQUIRES_APPROVAL = "write_requires_approval"


class ToolAuthorizationError(PermissionError):
    """Raised when a caller attempts unauthorized or unapproved tool execution."""


@dataclass(frozen=True)
class ToolContext:
    organization_id: str
    user_id: str
    role_code: str
    human_approved: bool = False
    approval_id: str | None = None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    access: ToolAccess
    allowed_roles: frozenset[str]
    input_schema: type[BaseModel]


class SearchKBInput(BaseModel):
    query: str
    equipment_id: str | None = None
    top_k: int = 6


class AnalyzeSensorInput(BaseModel):
    dataset_id: str
    methods: list[str] = ["zscore", "iqr", "isolation_forest"]


class CreateWorkOrderDraftInput(BaseModel):
    equipment_id: str | None = None
    title: str
    description: str
    priority: str = "medium"
    idempotency_key: str


class CreateIncidentDraftInput(BaseModel):
    equipment_id: str | None = None
    title: str
    description: str
    severity: str = "medium"
    idempotency_key: str


_ALL_ROLES = frozenset(r.value for r in RoleCode)
_APPROVER_ROLES = frozenset(
    {
        RoleCode.ORG_ADMIN.value,
        RoleCode.MAINTENANCE_ENGINEER.value,
        RoleCode.PLANT_MANAGER.value,
    }
)

TOOL_REGISTRY: dict[str, ToolSpec] = {
    "search_knowledge_base": ToolSpec(
        name="search_knowledge_base",
        description="Read-only hybrid RAG search across tenant manuals & SOPs.",
        access=ToolAccess.READ_ONLY,
        allowed_roles=_ALL_ROLES,
        input_schema=SearchKBInput,
    ),
    "analyze_sensor_data": ToolSpec(
        name="analyze_sensor_data",
        description="Deterministic Python anomaly analysis (Z-score, IQR, IsolationForest).",
        access=ToolAccess.READ_ONLY,
        allowed_roles=_ALL_ROLES,
        input_schema=AnalyzeSensorInput,
    ),
    "create_work_order": ToolSpec(
        name="create_work_order",
        description="Create an approved maintenance work order (requires HITL approval).",
        access=ToolAccess.WRITE_REQUIRES_APPROVAL,
        allowed_roles=_APPROVER_ROLES,
        input_schema=CreateWorkOrderDraftInput,
    ),
    "create_incident": ToolSpec(
        name="create_incident",
        description="Create an approved maintenance incident record (requires HITL approval).",
        access=ToolAccess.WRITE_REQUIRES_APPROVAL,
        allowed_roles=_APPROVER_ROLES,
        input_schema=CreateIncidentDraftInput,
    ),
}


def compute_idempotency_key(
    *, thread_id: str, approval_id: str, action_index: int, action_type: str
) -> str:
    """Deterministic SHA-256 idempotency key preventing duplicate side effects on retry."""
    raw = f"{thread_id}:{approval_id}:{action_index}:{action_type}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def authorize_and_validate_tool(
    tool_name: str,
    raw_input: dict[str, Any],
    ctx: ToolContext,
) -> tuple[ToolSpec, BaseModel]:
    """Enforce registry allowlist, RBAC role check, approval gate, and input schema."""
    spec = TOOL_REGISTRY.get(tool_name)
    if spec is None:
        raise ToolAuthorizationError(f"Unknown or disallowed tool: '{tool_name}'.")
    if ctx.role_code not in spec.allowed_roles:
        raise ToolAuthorizationError(
            f"Role '{ctx.role_code}' is not authorized to execute '{tool_name}'."
        )
    if spec.access == ToolAccess.WRITE_REQUIRES_APPROVAL and not ctx.human_approved:
        raise ToolAuthorizationError(
            f"Tool '{tool_name}' requires explicit human approval before execution."
        )
    validated = spec.input_schema.model_validate(raw_input)
    return spec, validated
