"""Health and system metadata API endpoints."""

import platform

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.core.logging import request_id_ctx
from app.schemas.health import HealthResponse, PhaseInfo, SystemOverviewResponse
from app.services.health import run_health_checks

router = APIRouter(tags=["System & Health"])


@router.get("/health", response_model=HealthResponse, summary="Live dependency health check")
async def get_health() -> HealthResponse:
    """Return actual connectivity status of PostgreSQL, Qdrant, and Redis."""
    settings = get_settings()
    return await run_health_checks(settings, request_id=request_id_ctx.get())


@router.get("/health/ready", response_model=HealthResponse, summary="Readiness probe")
async def get_readiness(response: Response) -> HealthResponse:
    """Return 200 only when all required dependencies are healthy; otherwise 503."""
    settings = get_settings()
    result = await run_health_checks(settings, request_id=request_id_ctx.get())
    if result.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result


@router.get(
    "/system/overview",
    response_model=SystemOverviewResponse,
    summary="Runtime overview & active phase status",
)
async def get_system_overview() -> SystemOverviewResponse:
    """Expose non-sensitive runtime metadata and truthful module progress."""
    settings = get_settings()
    return SystemOverviewResponse(
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        python_version=platform.python_version(),
        api_prefix=settings.api_v1_prefix,
        active_phase="v0.1.0 — local release",
        safety_mode="Advisory Only — Human Approval Required for Write Actions",
        phases=[
            PhaseInfo(
                phase="P0",
                name="Discovery & Architecture",
                status="completed",
                summary="PRD, ADRs, RAG/LangGraph specs, DB schema, API contract, threat model.",
            ),
            PhaseInfo(
                phase="P1",
                name="SaaS Foundation",
                status="completed",
                summary=(
                    "Auth/JWT/RBAC, Equipment CRUD, Live Dashboard, and Team/Audit UI built; "
                    "live Postgres migration run pending."
                ),
            ),
            PhaseInfo(
                phase="P2",
                name="Knowledge Base & Hybrid RAG",
                status="completed",
                summary=(
                    "Validation, multi-format parsing, chunking, embeddings, Qdrant tenant filter, "
                    "Hybrid RRF, citations & /knowledge UI built; live Qdrant/PG test pending."
                ),
            ),
            PhaseInfo(
                phase="P3",
                name="AI Copilot",
                status="completed",
                summary=(
                    "LLM abstraction, versioned prompts, SSE chat, epistemic separation & "
                    "/copilot UI built; live DB/API key test pending."
                ),
            ),
            PhaseInfo(
                phase="P4",
                name="LangGraph Investigation Engine",
                status="completed",
                summary=(
                    "9-node stateful graph, tool registry, HITL interrupt/resume, idempotency, "
                    "migration 0005 & /investigations UI built; PostgresSaver prod swap pending."
                ),
            ),
            PhaseInfo(
                phase="P5",
                name="Industrial Sensor Analytics",
                status="completed",
                summary=(
                    "Pandas/NumPy/SKLearn pipeline, Z-score/IQR/IsolationForest, quality checks, "
                    "heuristic fault indicators, migration 0006 & /sensors UI built."
                ),
            ),
            PhaseInfo(
                phase="P6",
                name="Work Orders & BI Reporting",
                status="completed",
                summary=(
                    "Incidents, work orders, technician assignments, notifications, CSV exports, "
                    "live dashboard SQL, demo seed & /incidents + /work-orders UI built."
                ),
            ),
        ],
    )
