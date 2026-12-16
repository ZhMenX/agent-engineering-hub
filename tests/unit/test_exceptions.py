"""Exception handling tests."""

from fastapi.testclient import TestClient

from backend.core.exceptions import AppError
from backend.main import create_app


def test_app_error_returns_unified_payload(app):
    @app.get("/api/_test/app-error")
    def raise_app_error():
        raise AppError(
            "task not found",
            code="TASK_NOT_FOUND",
            status_code=404,
            details={"task_id": "T-1"},
        )

    with TestClient(app) as client:
        response = client.get("/api/_test/app-error")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "TASK_NOT_FOUND",
            "message": "task not found",
            "details": {"task_id": "T-1"},
        }
    }


def test_validation_error_returns_unified_payload(app):
    @app.get("/api/_test/validate")
    def validate(count: int):
        return {"count": count}

    with TestClient(app) as client:
        response = client.get("/api/_test/validate", params={"count": "abc"})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["message"] == "Request validation failed"
    assert isinstance(body["error"]["details"], list)


def test_unhandled_error_hides_internal_details(settings):
    app = create_app(settings)

    @app.get("/api/_test/boom")
    def boom():
        raise RuntimeError("sensitive internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/_test/boom")

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "Internal server error",
        }
    }
