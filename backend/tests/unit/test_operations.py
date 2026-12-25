"""Unit & contract tests for Phase 6 incidents, work orders, state machines, and analytics."""

import uuid

import httpx
import pytest

from app.main import app
from app.services.operations import (
    TransitionError,
    validate_incident_transition,
    validate_work_order_transition,
)


def test_incident_state_machine_rules() -> None:
    # Allowed transitions
    validate_incident_transition("open", "investigating")
    validate_incident_transition(
        "in_progress",
        "resolved",
        root_cause="Worn drive-end bearing SKF 6310-2RS",
        corrective_action="Replaced bearing and realigned shaft",
    )

    # Resolving WITHOUT root cause or corrective action must fail
    with pytest.raises(TransitionError, match="root_cause and corrective_action"):
        validate_incident_transition("in_progress", "resolved")

    # Skipping closed -> resolved directly must fail
    with pytest.raises(TransitionError, match="Cannot transition"):
        validate_incident_transition("closed", "resolved")


def test_work_order_state_machine_rules() -> None:
    validate_work_order_transition("pending", "assigned")
    validate_work_order_transition("assigned", "in_progress")
    validate_work_order_transition("in_progress", "completed")

    with pytest.raises(TransitionError, match="Cannot transition"):
        validate_work_order_transition("completed", "in_progress")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/incidents"),
        ("POST", "/api/v1/incidents"),
        ("GET", "/api/v1/work-orders"),
        ("POST", "/api/v1/work-orders"),
        ("PATCH", f"/api/v1/work-orders/{uuid.uuid4()}"),
        ("GET", "/api/v1/analytics/overview"),
        ("GET", "/api/v1/analytics/export"),
        ("GET", "/api/v1/notifications"),
    ],
)
async def test_operations_routes_require_authentication(method: str, path: str) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.request(method, path)
    assert res.status_code == 401
