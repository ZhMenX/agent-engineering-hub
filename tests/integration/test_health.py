"""Health endpoint integration tests."""

from fastapi.testclient import TestClient

from backend import __version__
from backend.core.config import Settings
from backend.main import create_app


def test_health_returns_ok(app):
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "agent-engineering-hub",
        "version": __version__,
    }


def test_unknown_route_returns_unified_error(app):
    with TestClient(app) as client:
        response = client.get("/api/unknown")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_404"


def test_health_uses_configured_service_name(tmp_path):
    settings = Settings(
        _env_file=None,
        app_name="custom-service",
        environment="test",
        log_dir=tmp_path / "logs",
    )

    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "custom-service",
        "version": __version__,
    }
