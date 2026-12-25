"""Idempotent demo seed script for Apex Industrial Manufacturing (Demo Org).

Usage (from repo root, after PostgreSQL is running & migrations applied):
    backend/.venv/Scripts/python.exe scripts/seed_demo.py
"""

import asyncio
import io
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
# Same working directory as the API, so settings and ./var/storage resolve identically.
os.chdir(ROOT / "backend")

from fastapi import UploadFile  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.api.v1.documents import upload_document  # noqa: E402
from app.api.v1.sensors import upload_dataset  # noqa: E402
from app.core.rbac import RoleCode  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.session import get_session_factory  # noqa: E402
from app.models.documents import Document  # noqa: E402
from app.models.equipment import Equipment, EquipmentSensor  # noqa: E402
from app.models.identity import Organization, OrganizationMember, Role, User  # noqa: E402
from app.models.operations import Incident, WorkOrder  # noqa: E402
from app.models.sensors import SensorDataset  # noqa: E402


DEMO_EQUIP = [
    ("P-101", "Chilled Water Centrifugal Pump", "pump", "Grundfos", "CR-64", "Bay 1", "healthy"),
    ("M-102", "Primary Conveyor Induction Motor", "motor", "Siemens", "1LA7-163", "Line B", "attention"),
    ("C-201", "Rotary Screw Air Compressor", "compressor", "Atlas Copco", "GA-37", "Utility Room", "healthy"),
    ("HP-301", "Hydraulic Stamping Press", "press", "Schuler", "HP-250", "Line A", "maintenance"),
    ("CNC-401", "5-Axis CNC Machining Spindle", "cnc", "Haas", "UMC-750", "Cell 3", "critical"),
    ("CT-501", "Cooling Tower Induced Fan", "hvac", "Baltimore Aircoil", "VTI-90", "Roof West", "healthy"),
]


async def seed() -> None:
    session_factory = get_session_factory()
    async with session_factory() as db:
        org = (
            await db.execute(select(Organization).where(Organization.slug == "apex-demo-plant"))
        ).scalar_one_or_none()
        if org is None:
            org = Organization(
                name="Apex Industrial Manufacturing (Demo Org)",
                slug="apex-demo-plant",
                industry="Discrete Manufacturing",
                timezone="UTC",
                is_demo=True,
            )
            db.add(org)
            await db.flush()

        admin_role = (
            await db.execute(select(Role).where(Role.code == RoleCode.ORG_ADMIN.value))
        ).scalar_one()

        user = (
            await db.execute(select(User).where(User.email == "demo.admin@opspilot-demo.com"))
        ).scalar_one_or_none()
        if user is None:
            user = User(
                email="demo.admin@opspilot-demo.com",
                password_hash=hash_password("DemoOpsPilot!2026"),
                full_name="Demo Plant Administrator",
                is_email_verified=True,
            )
            db.add(user)
            await db.flush()
            db.add(
                OrganizationMember(
                    organization_id=org.id, user_id=user.id, role_id=admin_role.id
                )
            )

        eq_map: dict[str, Equipment] = {}
        for code, name, cat, oem, model, loc, status in DEMO_EQUIP:
            eq = (
                await db.execute(
                    select(Equipment).where(
                        Equipment.organization_id == org.id, Equipment.equipment_code == code
                    )
                )
            ).scalar_one_or_none()
            if eq is None:
                eq = Equipment(
                    organization_id=org.id,
                    equipment_code=code,
                    name=name,
                    category=cat,
                    manufacturer=oem,
                    model=model,
                    location=loc,
                    status=status,
                    data_origin="synthetic_demo",
                    created_by=user.id,
                )
                db.add(eq)
                await db.flush()
                if code == "M-102":
                    db.add_all(
                        [
                            EquipmentSensor(
                                organization_id=org.id,
                                equipment_id=eq.id,
                                sensor_key="vibration_rms",
                                display_name="Radial Vibration RMS",
                                unit="mm/s",
                                warning_max=4.5,
                                critical_max=7.1,
                            ),
                            EquipmentSensor(
                                organization_id=org.id,
                                equipment_id=eq.id,
                                sensor_key="bearing_temp_c",
                                display_name="Drive-End Bearing Temp",
                                unit="C",
                                warning_max=75.0,
                                critical_max=85.0,
                            ),
                        ]
                    )
            eq_map[code] = eq

        existing_inc = (
            await db.execute(
                select(Incident).where(
                    Incident.organization_id == org.id,
                    Incident.incident_code == "INC-DEMO-001",
                )
            )
        ).scalar_one_or_none()
        if existing_inc is None:
            inc = Incident(
                organization_id=org.id,
                equipment_id=eq_map["M-102"].id,
                incident_code="INC-DEMO-001",
                title="[DEMO] Elevated Radial Vibration on M-102",
                description="Synthetic demo alert: vibration climbed past 7.1 mm/s advisory limit.",
                severity="high",
                status="investigating",
                downtime_minutes=45,
                data_origin="synthetic_demo",
                created_by=user.id,
            )
            db.add(inc)
            await db.flush()
            db.add(
                WorkOrder(
                    organization_id=org.id,
                    equipment_id=eq_map["M-102"].id,
                    incident_id=inc.id,
                    work_order_code="WO-DEMO-001",
                    title="[DEMO] Inspect SKF 6310-2RS Drive-End Bearing",
                    description="Check lubrication and shaft alignment under LOTO procedure.",
                    priority="high",
                    status="pending",
                    data_origin="synthetic_demo",
                    created_by=user.id,
                )
            )

        await db.commit()

        # Load the sample manual and sensor log through the real upload handlers.
        ctx = SimpleNamespace(
            organization=SimpleNamespace(id=org.id), user=SimpleNamespace(id=user.id)
        )
        motor_id = eq_map["M-102"].id
        samples = ROOT / "datasets" / "synthetic"
        for model, filename, label in (
            (Document, "M-102_Induction_Motor_Manual.txt", "M-102 Induction Motor Manual"),
            (SensorDataset, "M-102_vibration_sample.csv", "M-102 Vibration Log (demo)"),
        ):
            found = await db.execute(select(model.id).where(model.organization_id == org.id))
            if found.first() is not None:
                continue
            upload = UploadFile(io.BytesIO((samples / filename).read_bytes()), filename=filename)
            if model is Document:
                await upload_document(upload, label, "manual", motor_id, ctx, db)
            else:
                await upload_dataset(upload, motor_id, label, ctx, db)

        print("Seeded Apex Demo Org (demo.admin@opspilot-demo.com / DemoOpsPilot!2026).")


if __name__ == "__main__":
    asyncio.run(seed())
