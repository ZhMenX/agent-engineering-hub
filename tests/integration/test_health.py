"""Health endpoint integration tests."""

from fastapi.testclient import TestClient

from backend import __version__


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
