"""Application configuration and shared settings for FogGuard backend (FG-008)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Minimal application settings for the FogGuard FastAPI service."""

    app_name: str = "FogGuard Backend API"
    app_version: str = "0.1.0"
    health_status: str = "healthy"


settings = Settings()
