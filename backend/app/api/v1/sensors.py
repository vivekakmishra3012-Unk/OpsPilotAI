"""Sensor dataset upload, validation, deterministic anomaly detection, and chart endpoints."""

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analytics.engine import (
    SensorValidationError,
    analyze_sensor_data,
    downsample_sensor_series,
    load_and_validate_sensor_csv,
)
from app.analytics.fault_model import get_trained_model_info
from app.api.deps import OrgContext, get_org_context, require_roles
from app.core.config import get_settings
from app.core.rbac import RoleCode
from app.db.session import get_db_session
from app.integrations.storage import get_storage_backend
from app.models.equipment import Equipment
from app.models.sensors import AnalysisResult, SensorDataset
from app.schemas.auth import MessageResponse
from app.schemas.sensors import (
    AnalysisResultResponse,
    AnalyzeDatasetRequest,
    SensorDatasetResponse,
    SensorSeriesPoint,
    SensorSeriesResponse,
)
from app.services.auth import write_audit_log

router = APIRouter(prefix="/sensors", tags=["Sensor Analytics"])


@router.get(
    "/model-info",
    summary="Inspect locally trained predictive maintenance fault model metadata & metrics",
)
async def trained_model_info() -> dict[str, object]:
    return get_trained_model_info()


def _to_ds_response(ds: SensorDataset) -> SensorDatasetResponse:
    latest_cnt = ds.results[0].anomaly_count if ds.results else None
    return SensorDatasetResponse(
        id=ds.id,
        organization_id=ds.organization_id,
        equipment_id=ds.equipment_id,
        name=ds.name,
        row_count=ds.row_count,
        columns_schema=ds.columns_schema or {},
        time_range_start=ds.time_range_start,
        time_range_end=ds.time_range_end,
        status=ds.status,
        quality_report=ds.quality_report,
        error_message=ds.error_message,
        data_origin=ds.data_origin,
        latest_anomaly_count=latest_cnt,
        created_at=ds.created_at,
    )


async def _get_org_dataset(
    db: AsyncSession, org_id: uuid.UUID, dataset_id: uuid.UUID
) -> SensorDataset:
    ds = (
        await db.execute(
            select(SensorDataset)
            .options(selectinload(SensorDataset.results))
            .where(
                SensorDataset.id == dataset_id,
                SensorDataset.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if ds is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sensor dataset not found."
        )
    return ds


@router.get(
    "/datasets",
    response_model=list[SensorDatasetResponse],
    summary="List organization sensor datasets",
)
async def list_datasets(
    equipment_id: uuid.UUID | None = Query(default=None),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> list[SensorDatasetResponse]:
    stmt = (
        select(SensorDataset)
        .options(selectinload(SensorDataset.results))
        .where(SensorDataset.organization_id == ctx.organization.id)
        .order_by(desc(SensorDataset.created_at))
        .limit(50)
    )
    if equipment_id is not None:
        stmt = stmt.where(SensorDataset.equipment_id == equipment_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [_to_ds_response(r) for r in rows]


@router.post(
    "/datasets",
    response_model=SensorDatasetResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload sensor CSV, validate quality, and run composite anomaly detection",
)
async def upload_dataset(
    file: UploadFile = File(...),
    equipment_id: uuid.UUID = Form(...),
    name: str = Form(..., min_length=2, max_length=250),
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> SensorDatasetResponse:
    settings = get_settings()
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv sensor datasets are supported.",
        )
    raw = await file.read()
    if len(raw) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sensor CSV exceeds maximum upload size.",
        )

    eq = (
        await db.execute(
            select(Equipment.id).where(
                Equipment.id == equipment_id,
                Equipment.organization_id == ctx.organization.id,
            )
        )
    ).scalar_one_or_none()
    if eq is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Equipment not found."
        )

    try:
        loaded = load_and_validate_sensor_csv(raw)
    except SensorValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    storage = get_storage_backend()
    key = storage.build_key(ctx.organization.id, "csv")
    storage.put_bytes(key, raw)

    ds = SensorDataset(
        organization_id=ctx.organization.id,
        equipment_id=equipment_id,
        name=name.strip(),
        storage_key=key,
        row_count=int(len(loaded.df)),
        columns_schema={"timestamp_col": loaded.timestamp_col, "sensors": loaded.sensor_cols},
        time_range_start=loaded.time_range_start,
        time_range_end=loaded.time_range_end,
        status="analyzing",
        quality_report=loaded.quality_report,
        uploaded_by=ctx.user.id,
    )
    db.add(ds)
    await db.flush()

    output = analyze_sensor_data(loaded, method="composite")
    db.add(
        AnalysisResult(
            organization_id=ctx.organization.id,
            sensor_dataset_id=ds.id,
            equipment_id=equipment_id,
            method="composite",
            summary_stats=output["summary_stats"],
            anomalies=output["anomalies"],
            anomaly_count=output["anomaly_count"],
            fault_predictions=output["fault_predictions"],
            trend_observations=output["trend_observations"],
            execution_ms=output["execution_ms"],
        )
    )
    ds.status = "completed"
    await write_audit_log(
        db,
        action="sensor_dataset.analyzed",
        entity_type="sensor_dataset",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=ds.id,
        metadata={
            "name": ds.name,
            "rows": ds.row_count,
            "anomalies": output["anomaly_count"],
        },
    )
    await db.commit()
    return _to_ds_response(await _get_org_dataset(db, ctx.organization.id, ds.id))


@router.get(
    "/datasets/{dataset_id}",
    response_model=SensorDatasetResponse,
    summary="Get dataset metadata and quality report",
)
async def get_dataset(
    dataset_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> SensorDatasetResponse:
    return _to_ds_response(await _get_org_dataset(db, ctx.organization.id, dataset_id))


@router.post(
    "/datasets/{dataset_id}/analyze",
    response_model=AnalysisResultResponse,
    summary="Re-run deterministic anomaly detection with selected method",
)
async def reanalyze_dataset(
    dataset_id: uuid.UUID,
    body: AnalyzeDatasetRequest,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> AnalysisResultResponse:
    ds = await _get_org_dataset(db, ctx.organization.id, dataset_id)
    raw = get_storage_backend().get_bytes(ds.storage_key)
    loaded = load_and_validate_sensor_csv(raw)
    output = analyze_sensor_data(
        loaded, method=body.method, zscore_threshold=body.zscore_threshold
    )
    result = AnalysisResult(
        organization_id=ctx.organization.id,
        sensor_dataset_id=ds.id,
        equipment_id=ds.equipment_id,
        method=body.method,
        summary_stats=output["summary_stats"],
        anomalies=output["anomalies"],
        anomaly_count=output["anomaly_count"],
        fault_predictions=output["fault_predictions"],
        trend_observations=output["trend_observations"],
        execution_ms=output["execution_ms"],
    )
    db.add(result)
    await db.commit()
    await db.refresh(result)
    return AnalysisResultResponse(
        id=result.id,
        sensor_dataset_id=result.sensor_dataset_id,
        equipment_id=result.equipment_id,
        method=result.method,
        summary_stats=result.summary_stats,
        anomalies=result.anomalies,
        anomaly_count=result.anomaly_count,
        fault_predictions=result.fault_predictions,
        trend_observations=result.trend_observations,
        is_experimental=result.is_experimental,
        execution_ms=result.execution_ms,
        created_at=result.created_at,
    )


@router.get(
    "/datasets/{dataset_id}/results",
    response_model=list[AnalysisResultResponse],
    summary="Get analysis results for a dataset",
)
async def get_dataset_results(
    dataset_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> list[AnalysisResultResponse]:
    ds = await _get_org_dataset(db, ctx.organization.id, dataset_id)
    return [
        AnalysisResultResponse(
            id=r.id,
            sensor_dataset_id=r.sensor_dataset_id,
            equipment_id=r.equipment_id,
            method=r.method,
            summary_stats=r.summary_stats,
            anomalies=r.anomalies,
            anomaly_count=r.anomaly_count,
            fault_predictions=r.fault_predictions,
            trend_observations=r.trend_observations,
            is_experimental=r.is_experimental,
            execution_ms=r.execution_ms,
            created_at=r.created_at,
        )
        for r in ds.results
    ]


@router.get(
    "/datasets/{dataset_id}/series",
    response_model=SensorSeriesResponse,
    summary="Downsampled sensor time-series with anomaly markers",
)
async def get_dataset_series(
    dataset_id: uuid.UUID,
    sensor: str = Query(...),
    max_points: int = Query(default=500, ge=20, le=2000),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> SensorSeriesResponse:
    ds = await _get_org_dataset(db, ctx.organization.id, dataset_id)
    raw = get_storage_backend().get_bytes(ds.storage_key)
    loaded = load_and_validate_sensor_csv(raw)
    anomaly_ts = (
        {str(a.get("timestamp")) for a in ds.results[0].anomalies} if ds.results else set()
    )
    try:
        pts = downsample_sensor_series(
            loaded, sensor=sensor, anomaly_timestamps=anomaly_ts, max_points=max_points
        )
    except SensorValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return SensorSeriesResponse(
        dataset_id=ds.id,
        sensor=sensor,
        points=[SensorSeriesPoint(**p) for p in pts],
    )


@router.delete(
    "/datasets/{dataset_id}",
    response_model=MessageResponse,
    summary="Delete sensor dataset and stored CSV",
)
async def delete_dataset(
    dataset_id: uuid.UUID,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> MessageResponse:
    ds = await _get_org_dataset(db, ctx.organization.id, dataset_id)
    try:
        get_storage_backend().delete(ds.storage_key)
    except Exception:
        pass
    name = ds.name
    await db.delete(ds)
    await db.commit()
    return MessageResponse(message=f"Sensor dataset '{name}' deleted.")
