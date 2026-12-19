"""Automated tests for the FogGuard FastAPI app and /health endpoint (FG-008)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app, create_app

BUILTIN_DOC_PATHS = {
    "/openapi.json",
    "/docs",
    "/docs/oauth2-redirect",
    "/redoc",
}


def test_app_imports_and_factory() -> None:
    """Verify the FastAPI application imports and constructs cleanly."""
    created = create_app()
    assert isinstance(app, FastAPI)
    assert isinstance(created, FastAPI)


def test_health_endpoint_returns_exact_payload() -> None:
    """Verify GET /health returns HTTP 200 with {"status": "healthy"}."""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_no_unintended_endpoints_exposed() -> None:
    """Verify only /health is exposed in the application OpenAPI schema."""
    openapi_paths = set(app.openapi().get("paths", {}).keys())
    assert openapi_paths == {"/health"}

    client = TestClient(app)
    assert client.get("/api/v1/trains").status_code == 404
    assert client.post("/api/v1/predictions", json={}).status_code == 404
