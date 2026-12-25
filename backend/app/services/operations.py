"""Enforced lifecycle state machines & idempotent operational business logic."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.operations import WorkOrder

INCIDENT_TRANSITIONS: dict[str, frozenset[str]] = {
    "open": frozenset({"investigating", "awaiting_approval", "in_progress", "closed"}),
    "investigating": frozenset({"awaiting_approval", "in_progress", "resolved", "closed"}),
    "awaiting_approval": frozenset({"in_progress", "investigating", "closed"}),
    "in_progress": frozenset({"resolved", "investigating"}),
    "resolved": frozenset({"closed", "in_progress"}),
    "closed": frozenset({"open"}),  # Explicit reopen allowed
}

WORK_ORDER_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"assigned", "in_progress", "cancelled"}),
    "assigned": frozenset({"in_progress", "cancelled", "pending"}),
    "in_progress": frozenset({"completed", "cancelled", "assigned"}),
    "completed": frozenset(),
    "cancelled": frozenset({"pending"}),
}


class TransitionError(ValueError):
    """Raised when an invalid incident or work order lifecycle transition is attempted."""


def validate_incident_transition(
    current: str,
    target: str,
    *,
    root_cause: str | None = None,
    corrective_action: str | None = None,
) -> None:
    if current == target:
        return
    allowed = INCIDENT_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise TransitionError(
            f"Cannot transition incident from '{current}' to '{target}'. "
            f"Allowed: {', '.join(sorted(allowed)) or 'none'}."
        )
    if target == "resolved" and not (
        (root_cause or "").strip() and (corrective_action or "").strip()
    ):
        raise TransitionError(
            "Both root_cause and corrective_action are required before resolving an incident."
        )


def validate_work_order_transition(current: str, target: str) -> None:
    if current == target:
        return
    allowed = WORK_ORDER_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise TransitionError(
            f"Cannot transition work order from '{current}' to '{target}'. "
            f"Allowed: {', '.join(sorted(allowed)) or 'none'}."
        )


def generate_code(prefix: str) -> str:
    year = datetime.now(UTC).year
    return f"{prefix}-{year}-{uuid.uuid4().hex[:6].upper()}"


async def create_work_order_idempotent(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    created_by: uuid.UUID,
    equipment_id: uuid.UUID | None,
    title: str,
    description: str,
    priority: str,
    idempotency_key: str,
    ai_generated: bool = True,
) -> tuple[WorkOrder, bool]:
    """Create a work order once per (organization_id, idempotency_key).

    Returns (work_order, created_new).
    """
    existing = (
        await db.execute(
            select(WorkOrder).where(
                WorkOrder.organization_id == organization_id,
                WorkOrder.idempotency_key == idempotency_key,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    wo = WorkOrder(
        organization_id=organization_id,
        equipment_id=equipment_id,
        work_order_code=generate_code("WO"),
        title=title[:300],
        description=description,
        priority=priority if priority in {"low", "medium", "high", "critical"} else "medium",
        status="pending",
        ai_generated=ai_generated,
        idempotency_key=idempotency_key,
        created_by=created_by,
    )
    db.add(wo)
    await db.flush()
    return wo, True
