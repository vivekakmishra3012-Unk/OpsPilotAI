"""Unit and security contract tests for Equipment & Sensor Channel APIs."""

import uuid

import httpx
import pytest
from pydantic import ValidationError

from app.main import app
from app.schemas.equipment import EquipmentCreateRequest, SensorCreateRequest


def test_equipment_code_normalization_and_validation() -> None:
    req = EquipmentCreateRequest(equipment_code=" m-102 ", name="Induction Motor", category="Motor")
    assert req.equipment_code == "M-102"
    assert req.category == "motor"

    with pytest.raises(ValidationError):
        EquipmentCreateRequest(equipment_code="bad code!", name="Pump", category="pump")


def test_sensor_threshold_validation() -> None:
    valid = SensorCreateRequest(
        sensor_key="Bearing Temp-C",
        display_name="Bearing Temperature",
        unit="C",
        warning_min=10,
        warning_max=75,
        critical_min=0,
        critical_max=95,
    )
    assert valid.sensor_key == "bearing_temp_c"

    # warning_min >= warning_max must fail
    with pytest.raises(ValidationError):
        SensorCreateRequest(
            sensor_key="temp", display_name="Temp", unit="C", warning_min=80, warning_max=70
        )

    # critical_max < warning_max must fail
    with pytest.raises(ValidationError):
        SensorCreateRequest(
            sensor_key="vib",
            display_name="Vibration",
            unit="mm/s",
            warning_max=7.5,
            critical_max=5.0,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/equipment"),
        ("POST", "/api/v1/equipment"),
        ("GET", f"/api/v1/equipment/{uuid.uuid4()}"),
        ("PATCH", f"/api/v1/equipment/{uuid.uuid4()}"),
        ("DELETE", f"/api/v1/equipment/{uuid.uuid4()}"),
        ("GET", f"/api/v1/equipment/{uuid.uuid4()}/sensors"),
        ("POST", f"/api/v1/equipment/{uuid.uuid4()}/sensors"),
    ],
)
async def test_equipment_routes_require_authentication(method: str, path: str) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.request(method, path)
    assert res.status_code == 401
