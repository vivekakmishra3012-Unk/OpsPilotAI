"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.documents import router as documents_router
from app.api.v1.equipment import router as equipment_router
from app.api.v1.evaluations import router as evaluations_router
from app.api.v1.health import router as health_router
from app.api.v1.investigations import router as investigations_router
from app.api.v1.operations import router as operations_router
from app.api.v1.organizations import router as organizations_router
from app.api.v1.sensors import router as sensors_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(organizations_router)
api_router.include_router(equipment_router)
api_router.include_router(dashboard_router)
api_router.include_router(documents_router)
api_router.include_router(conversations_router)
api_router.include_router(investigations_router)
api_router.include_router(sensors_router)
api_router.include_router(operations_router)
api_router.include_router(evaluations_router)
