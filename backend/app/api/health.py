"""Health check router for the FogGuard FastAPI backend (FG-008)."""

from fastapi import APIRouter

from app.core.config import settings
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, status_code=200)
def get_health() -> HealthResponse:
    """Return service health status."""
    return HealthResponse(status=settings.health_status)
