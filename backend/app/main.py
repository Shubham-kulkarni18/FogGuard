"""FogGuard FastAPI application entrypoint (FG-008)."""

from fastapi import FastAPI

from app.api.health import router as health_router
from app.core.config import settings


def create_app() -> FastAPI:
    """Create and configure the FogGuard FastAPI application."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
    )
    application.include_router(health_router)
    return application


app = create_app()
