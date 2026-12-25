"""Unit and auth contract tests for live Dashboard endpoints."""

import httpx
import pytest

from app.main import app


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/dashboard/summary",
        "/api/v1/dashboard/activity",
    ],
)
async def test_dashboard_routes_require_authentication(path: str) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get(path)
    assert res.status_code == 401
