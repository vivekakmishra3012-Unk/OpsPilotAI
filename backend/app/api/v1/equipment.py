"""Tenant-scoped Equipment and Sensor Channel Registry REST endpoints."""

import math
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import OrgContext, get_org_context, require_roles
from app.core.rbac import RoleCode
from app.db.session import get_db_session
from app.models.documents import Document
from app.models.equipment import Equipment, EquipmentSensor
from app.models.operations import Incident, WorkOrder
from app.schemas.auth import MessageResponse
from app.schemas.equipment import (
    EquipmentCreateRequest,
    EquipmentDetailResponse,
    EquipmentListResponse,
    EquipmentResponse,
    EquipmentStatus,
    EquipmentUpdateRequest,
    SensorCreateRequest,
    SensorResponse,
)
from app.services.auth import write_audit_log

router = APIRouter(prefix="/equipment", tags=["Equipment & Sensors"])


def _to_equipment_response(item: Equipment, sensor_count: int) -> EquipmentResponse:
    return EquipmentResponse(
        id=item.id,
        organization_id=item.organization_id,
        equipment_code=item.equipment_code,
        name=item.name,
        category=item.category,
        manufacturer=item.manufacturer,
        model=item.model,
        serial_number=item.serial_number,
        location=item.location,
        installation_date=item.installation_date,
        status=item.status,  # type: ignore[arg-type]
        operating_parameters=item.operating_parameters or {},
        data_origin=item.data_origin,
        archived_at=item.archived_at,
        sensor_count=sensor_count,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


async def _get_org_equipment(
    db: AsyncSession, org_id: uuid.UUID, equipment_id: uuid.UUID, *, include_sensors: bool = False
) -> Equipment:
    stmt = select(Equipment).where(
        Equipment.id == equipment_id,
        Equipment.organization_id == org_id,
    )
    if include_sensors:
        stmt = stmt.options(selectinload(Equipment.sensors))
    item = (await db.execute(stmt)).scalar_one_or_none()
    if item is None:
        # Return 404 (not 403) so cross-tenant IDs never reveal existence
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found.")
    return item


@router.get("", response_model=EquipmentListResponse, summary="List organization equipment")
async def list_equipment(
    q: str | None = Query(default=None, max_length=120),
    status_filter: EquipmentStatus | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None, max_length=100),
    include_archived: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> EquipmentListResponse:
    base_filter = [Equipment.organization_id == ctx.organization.id]
    if not include_archived and status_filter != "archived":
        base_filter.append(Equipment.archived_at.is_(None))
    if status_filter is not None:
        base_filter.append(Equipment.status == status_filter)
    if category:
        base_filter.append(Equipment.category == category.strip().lower())
    if q:
        term = f"%{q.strip()}%"
        base_filter.append(
            or_(
                Equipment.equipment_code.ilike(term),
                Equipment.name.ilike(term),
                Equipment.location.ilike(term),
                Equipment.manufacturer.ilike(term),
            )
        )

    total = int(
        (await db.execute(select(func.count(Equipment.id)).where(*base_filter))).scalar_one()
    )
    sensor_count_sq = (
        select(EquipmentSensor.equipment_id, func.count(EquipmentSensor.id).label("cnt"))
        .where(EquipmentSensor.organization_id == ctx.organization.id)
        .group_by(EquipmentSensor.equipment_id)
        .subquery()
    )
    stmt = (
        select(Equipment, func.coalesce(sensor_count_sq.c.cnt, 0))
        .outerjoin(sensor_count_sq, Equipment.id == sensor_count_sq.c.equipment_id)
        .where(*base_filter)
        .order_by(Equipment.equipment_code.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).all()

    cat_stmt = (
        select(Equipment.category)
        .where(Equipment.organization_id == ctx.organization.id)
        .distinct()
        .order_by(Equipment.category.asc())
    )
    categories = [str(c) for c in (await db.execute(cat_stmt)).scalars().all()]

    return EquipmentListResponse(
        items=[_to_equipment_response(eq, int(cnt)) for eq, cnt in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)) if total else 1,
        categories=categories,
    )


@router.post(
    "",
    response_model=EquipmentDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register new equipment (org_admin / maintenance_engineer)",
)
async def create_equipment(
    body: EquipmentCreateRequest,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> EquipmentDetailResponse:
    dup = (
        await db.execute(
            select(Equipment.id).where(
                Equipment.organization_id == ctx.organization.id,
                Equipment.equipment_code == body.equipment_code,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Equipment code '{body.equipment_code}' already exists in this organization.",
        )

    item = Equipment(
        organization_id=ctx.organization.id,
        equipment_code=body.equipment_code,
        name=body.name.strip(),
        category=body.category,
        manufacturer=body.manufacturer,
        model=body.model,
        serial_number=body.serial_number,
        location=body.location,
        installation_date=body.installation_date,
        status=body.status,
        operating_parameters=body.operating_parameters,
        created_by=ctx.user.id,
    )
    db.add(item)
    await db.flush()
    await write_audit_log(
        db,
        action="equipment.created",
        entity_type="equipment",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=item.id,
        metadata={"equipment_code": item.equipment_code, "category": item.category},
    )
    await db.commit()
    await db.refresh(item)
    return EquipmentDetailResponse(
        **_to_equipment_response(item, 0).model_dump(),
        sensors=[],
    )


@router.get(
    "/{equipment_id}",
    response_model=EquipmentDetailResponse,
    summary="Get equipment 360° profile",
)
async def get_equipment_detail(
    equipment_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> EquipmentDetailResponse:
    item = await _get_org_equipment(db, ctx.organization.id, equipment_id, include_sensors=True)
    counts: dict[str, int] = {}
    for field, model in (
        ("document_count", Document),
        ("incident_count", Incident),
        ("work_order_count", WorkOrder),
    ):
        counts[field] = (
            await db.execute(
                select(func.count(model.id)).where(
                    model.organization_id == ctx.organization.id,
                    model.equipment_id == equipment_id,
                )
            )
        ).scalar_one()
    base = _to_equipment_response(item, len(item.sensors)).model_dump()
    return EquipmentDetailResponse(
        **{**base, **counts},
        sensors=[SensorResponse.model_validate(s) for s in item.sensors],
    )


@router.patch(
    "/{equipment_id}",
    response_model=EquipmentDetailResponse,
    summary="Update equipment attributes (org_admin / maintenance_engineer)",
)
async def update_equipment(
    equipment_id: uuid.UUID,
    body: EquipmentUpdateRequest,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> EquipmentDetailResponse:
    item = await _get_org_equipment(db, ctx.organization.id, equipment_id, include_sensors=True)
    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if field == "name" and isinstance(value, str):
            value = value.strip()
        setattr(item, field, value)

    if body.status == "archived" and item.archived_at is None:
        item.archived_at = datetime.now(UTC)
    elif body.status is not None and body.status != "archived":
        item.archived_at = None

    if updates:
        await write_audit_log(
            db,
            action="equipment.updated",
            entity_type="equipment",
            organization_id=ctx.organization.id,
            actor_user_id=ctx.user.id,
            entity_id=item.id,
            metadata={"fields": sorted(updates.keys())},
        )
    await db.commit()
    await db.refresh(item)
    return EquipmentDetailResponse(
        **_to_equipment_response(item, len(item.sensors)).model_dump(),
        sensors=[SensorResponse.model_validate(s) for s in item.sensors],
    )


@router.delete(
    "/{equipment_id}",
    response_model=MessageResponse,
    summary="Soft-archive equipment preserving maintenance history",
)
async def archive_equipment(
    equipment_id: uuid.UUID,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> MessageResponse:
    item = await _get_org_equipment(db, ctx.organization.id, equipment_id)
    item.status = "archived"
    item.archived_at = datetime.now(UTC)
    await write_audit_log(
        db,
        action="equipment.archived",
        entity_type="equipment",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=item.id,
        metadata={"equipment_code": item.equipment_code},
    )
    await db.commit()
    return MessageResponse(message=f"Equipment {item.equipment_code} archived.")


@router.get(
    "/{equipment_id}/sensors",
    response_model=list[SensorResponse],
    summary="List configured sensor channels",
)
async def list_sensors(
    equipment_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> list[SensorResponse]:
    item = await _get_org_equipment(db, ctx.organization.id, equipment_id, include_sensors=True)
    return [SensorResponse.model_validate(s) for s in item.sensors]


@router.post(
    "/{equipment_id}/sensors",
    response_model=SensorResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add sensor channel definition (org_admin / maintenance_engineer)",
)
async def add_sensor(
    equipment_id: uuid.UUID,
    body: SensorCreateRequest,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> SensorResponse:
    item = await _get_org_equipment(db, ctx.organization.id, equipment_id)
    dup = (
        await db.execute(
            select(EquipmentSensor.id).where(
                EquipmentSensor.equipment_id == item.id,
                EquipmentSensor.sensor_key == body.sensor_key,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Sensor channel '{body.sensor_key}' already exists on this equipment.",
        )

    sensor = EquipmentSensor(
        organization_id=ctx.organization.id,
        equipment_id=item.id,
        sensor_key=body.sensor_key,
        display_name=body.display_name.strip(),
        unit=body.unit.strip(),
        warning_min=body.warning_min,
        warning_max=body.warning_max,
        critical_min=body.critical_min,
        critical_max=body.critical_max,
    )
    db.add(sensor)
    await db.commit()
    await db.refresh(sensor)
    return SensorResponse.model_validate(sensor)


@router.delete(
    "/{equipment_id}/sensors/{sensor_id}",
    response_model=MessageResponse,
    summary="Remove sensor channel definition",
)
async def delete_sensor(
    equipment_id: uuid.UUID,
    sensor_id: uuid.UUID,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> MessageResponse:
    sensor = (
        await db.execute(
            select(EquipmentSensor).where(
                EquipmentSensor.id == sensor_id,
                EquipmentSensor.equipment_id == equipment_id,
                EquipmentSensor.organization_id == ctx.organization.id,
            )
        )
    ).scalar_one_or_none()
    if sensor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sensor channel not found."
        )
    await db.delete(sensor)
    await db.commit()
    return MessageResponse(message=f"Sensor channel '{sensor.sensor_key}' removed.")
