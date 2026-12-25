"""Live dependency health probes (PostgreSQL, Qdrant, Redis).

Every probe reports actual runtime connectivity and never fabricates status.
"""

import asyncio
import time
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx
from redis.asyncio import Redis
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import get_engine
from app.schemas.health import DependencyHealth, HealthResponse


def _mask_endpoint(raw_url: str) -> str:
    """Return host:port without leaking credentials or query secrets."""
    parsed = urlparse(raw_url)
    host = parsed.hostname or "unknown"
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{host}{port}"


async def probe_postgres(settings: Settings) -> DependencyHealth:
    endpoint = _mask_endpoint(settings.database_url)
    start = time.perf_counter()
    try:
        engine = get_engine()
        async with asyncio.timeout(settings.health_check_timeout_seconds):
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        latency = round((time.perf_counter() - start) * 1000, 1)
        return DependencyHealth(
            name="PostgreSQL",
            status="healthy",
            latency_ms=latency,
            endpoint_hint=endpoint,
            message="Primary relational store responded to SELECT 1.",
        )
    except Exception as exc:
        latency = round((time.perf_counter() - start) * 1000, 1)
        return DependencyHealth(
            name="PostgreSQL",
            status="unreachable",
            latency_ms=latency,
            endpoint_hint=endpoint,
            message=(
                f"Connection failed ({type(exc).__name__}). "
                "Start Postgres or configure DATABASE_URL."
            ),
        )


async def probe_qdrant(settings: Settings) -> DependencyHealth:
    endpoint = _mask_endpoint(settings.qdrant_url)
    url = f"{settings.qdrant_url.rstrip('/')}/healthz"
    headers = {"api-key": settings.qdrant_api_key} if settings.qdrant_api_key else {}
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=settings.health_check_timeout_seconds) as client:
            response = await client.get(url, headers=headers)
        latency = round((time.perf_counter() - start) * 1000, 1)
        if response.status_code == 200:
            return DependencyHealth(
                name="Qdrant",
                status="healthy",
                latency_ms=latency,
                endpoint_hint=endpoint,
                message="Vector engine responded OK on /healthz.",
            )
        return DependencyHealth(
            name="Qdrant",
            status="degraded",
            latency_ms=latency,
            endpoint_hint=endpoint,
            message=f"Unexpected HTTP status {response.status_code} from Qdrant.",
        )
    except Exception as exc:
        latency = round((time.perf_counter() - start) * 1000, 1)
        return DependencyHealth(
            name="Qdrant",
            status="unreachable",
            latency_ms=latency,
            endpoint_hint=endpoint,
            message=(
                f"Connection failed ({type(exc).__name__}). "
                "Start Qdrant or configure QDRANT_URL."
            ),
        )


async def probe_redis(settings: Settings) -> DependencyHealth:
    endpoint = _mask_endpoint(settings.redis_url)
    start = time.perf_counter()
    client: Redis | None = None
    try:
        client = Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=settings.health_check_timeout_seconds,
            socket_timeout=settings.health_check_timeout_seconds,
        )
        async with asyncio.timeout(settings.health_check_timeout_seconds):
            pong = await client.ping()
        latency = round((time.perf_counter() - start) * 1000, 1)
        return DependencyHealth(
            name="Redis",
            status="healthy" if pong else "degraded",
            latency_ms=latency,
            endpoint_hint=endpoint,
            message="Broker and cache store responded to PING." if pong else "PING returned falsy.",
        )
    except Exception as exc:
        latency = round((time.perf_counter() - start) * 1000, 1)
        return DependencyHealth(
            name="Redis",
            status="unreachable",
            latency_ms=latency,
            endpoint_hint=endpoint,
            message=(
                f"Connection failed ({type(exc).__name__}). "
                "Start Redis or configure REDIS_URL."
            ),
        )
    finally:
        if client is not None:
            try:
                await client.aclose()
            except Exception:
                pass


async def run_health_checks(settings: Settings, request_id: str | None = None) -> HealthResponse:
    """Execute all infrastructure health probes concurrently."""
    pg, qdrant, redis = await asyncio.gather(
        probe_postgres(settings),
        probe_qdrant(settings),
        probe_redis(settings),
    )
    deps = {
        "postgres": pg,
        "qdrant": qdrant,
        "redis": redis,
    }
    overall_ok = all(d.status == "healthy" for d in deps.values())
    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        status="ok" if overall_ok else "degraded",
        timestamp=datetime.now(UTC),
        request_id=request_id,
        dependencies=deps,
    )
