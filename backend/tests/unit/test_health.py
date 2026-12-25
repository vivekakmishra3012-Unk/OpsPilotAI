"""Unit tests for Task 1.1 FastAPI bootstrap, middleware, and health endpoints."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.main import app
from app.schemas.health import DependencyHealth, HealthResponse


def _mock_health(status: str = "ok") -> HealthResponse:
    dep_status = "healthy" if status == "ok" else "unreachable"
    return HealthResponse(
        service="OpsPilot AI",
        version="0.1.0",
        environment="testing",
        status=status,  # type: ignore[arg-type]
        timestamp=datetime.now(UTC),
        request_id="req_test123",
        dependencies={
            "postgres": DependencyHealth(
                name="PostgreSQL",
                status=dep_status,  # type: ignore[arg-type]
                latency_ms=4.2,
                endpoint_hint="postgresql+asyncpg://localhost:5432",
                message="ok" if status == "ok" else "down",
            ),
            "qdrant": DependencyHealth(
                name="Qdrant",
                status=dep_status,  # type: ignore[arg-type]
                latency_ms=6.1,
                endpoint_hint="http://localhost:6333",
                message="ok" if status == "ok" else "down",
            ),
            "redis": DependencyHealth(
                name="Redis",
                status=dep_status,  # type: ignore[arg-type]
                latency_ms=1.5,
                endpoint_hint="redis://localhost:6379",
                message="ok" if status == "ok" else "down",
            ),
        },
    )


@pytest.mark.asyncio
async def test_root_endpoint_returns_service_metadata() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/")
    assert res.status_code == 200
    body = res.json()
    assert body["service"] == "OpsPilot AI"
    assert body["health"] == "/api/v1/health"
    assert res.headers.get("X-Request-Id", "").startswith("req_")


@pytest.mark.asyncio
async def test_health_endpoint_ok() -> None:
    transport = httpx.ASGITransport(app=app)
    with patch(
        "app.api.v1.health.run_health_checks",
        new=AsyncMock(return_value=_mock_health("ok")),
    ):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert set(body["dependencies"].keys()) == {"postgres", "qdrant", "redis"}


@pytest.mark.asyncio
async def test_readiness_returns_503_when_degraded() -> None:
    transport = httpx.ASGITransport(app=app)
    with patch(
        "app.api.v1.health.run_health_checks",
        new=AsyncMock(return_value=_mock_health("degraded")),
    ):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/v1/health/ready")
    assert res.status_code == 503
    assert res.json()["status"] == "degraded"


@pytest.mark.asyncio
async def test_system_overview_reports_phase_status() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/system/overview")
    assert res.status_code == 200
    body = res.json()
    assert body["app_name"] == "OpsPilot AI"
    statuses = {p["phase"]: p["status"] for p in body["phases"]}
    assert statuses["P0"] == "completed"
    assert statuses["P1"] == "completed"
    assert statuses["P2"] == "completed"
    assert statuses["P3"] == "completed"
    assert statuses["P4"] == "completed"
    assert statuses["P5"] == "completed"
    assert statuses["P6"] == "completed"
