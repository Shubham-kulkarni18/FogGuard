"""Pydantic schemas for backend health checks (FG-008)."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response schema for GET /health."""

    status: str
