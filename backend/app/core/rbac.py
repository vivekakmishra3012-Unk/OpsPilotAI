"""Canonical RBAC role codes and permission sets for OpsPilot AI."""

from enum import StrEnum


class RoleCode(StrEnum):
    ORG_ADMIN = "org_admin"
    MAINTENANCE_ENGINEER = "maintenance_engineer"
    MAINTENANCE_TECHNICIAN = "maintenance_technician"
    PLANT_MANAGER = "plant_manager"


ROLE_SEED_DEFINITIONS: list[dict[str, object]] = [
    {
        "code": RoleCode.ORG_ADMIN.value,
        "name": "Organization Administrator",
        "description": (
            "Full organization governance, user roles, equipment, docs, and AI settings."
        ),
        "permissions": [
            "org:manage",
            "org:members:manage",
            "audit:read",
            "equipment:read",
            "equipment:write",
            "documents:read",
            "documents:write",
            "copilot:use",
            "sensors:read",
            "sensors:write",
            "investigations:run",
            "approvals:decide",
            "incidents:read",
            "incidents:write",
            "work_orders:read",
            "work_orders:write",
            "work_orders:execute",
            "analytics:read",
            "evaluations:manage",
        ],
    },
    {
        "code": RoleCode.MAINTENANCE_ENGINEER.value,
        "name": "Maintenance Engineer",
        "description": "Diagnoses incidents, analyzes sensors, runs investigations, approves WOs.",
        "permissions": [
            "equipment:read",
            "equipment:write",
            "documents:read",
            "documents:write",
            "copilot:use",
            "sensors:read",
            "sensors:write",
            "investigations:run",
            "approvals:decide",
            "incidents:read",
            "incidents:write",
            "work_orders:read",
            "work_orders:write",
            "work_orders:execute",
            "analytics:read",
            "evaluations:read",
        ],
    },
    {
        "code": RoleCode.MAINTENANCE_TECHNICIAN.value,
        "name": "Maintenance Technician",
        "description": "Executes assigned work orders, logs findings, and uploads repair reports.",
        "permissions": [
            "equipment:read",
            "documents:read",
            "copilot:use",
            "incidents:read",
            "work_orders:read_assigned",
            "work_orders:execute_assigned",
        ],
    },
    {
        "code": RoleCode.PLANT_MANAGER.value,
        "name": "Plant Manager",
        "description": (
            "Monitors fleet reliability, reviews incidents, approves WOs, views analytics."
        ),
        "permissions": [
            "audit:read",
            "equipment:read",
            "documents:read",
            "copilot:use",
            "sensors:read",
            "investigations:run",
            "approvals:decide",
            "incidents:read",
            "incidents:write",
            "work_orders:read",
            "work_orders:write",
            "analytics:read",
            "evaluations:read",
        ],
    },
]

ROLE_PERMISSION_MAP: dict[str, frozenset[str]] = {
    str(item["code"]): frozenset(item["permissions"])  # type: ignore[arg-type]
    for item in ROLE_SEED_DEFINITIONS
}


def has_permission(role_code: str, permission: str) -> bool:
    """Return True if the role grants the given canonical permission."""
    return permission in ROLE_PERMISSION_MAP.get(role_code, frozenset())
