"""Tests for GET /health and the CORS policy around it."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.health import get_database_status
from app.logging_setup import configure_logging
from tests.constants import ALLOWED_ORIGIN, FAKE_DATABASE_PASSWORD


def test_health_is_ok_when_database_is_reachable(app: FastAPI, client: TestClient) -> None:
    # Replace only the database check; the rest of the request path is real.
    app.dependency_overrides[get_database_status] = lambda: "ok"

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_health_is_degraded_when_database_is_unreachable(client: TestClient) -> None:
    # No override: this runs the real psycopg connection attempt against a closed port.
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "degraded", "db": "error"}


def test_database_failure_is_logged_without_the_password(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    # The app fixture configured logging before capsys started capturing; configure it
    # again so the JSON handler writes to the stdout that capsys reads.
    configure_logging("INFO")

    client.get("/health")

    log_lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line]
    failure_lines = [
        line for line in log_lines if line["message"] == "Database health check failed"
    ]
    assert len(failure_lines) == 1
    assert "error" in failure_lines[0]
    assert FAKE_DATABASE_PASSWORD not in json.dumps(log_lines)


def test_cors_allows_the_configured_origin(client: TestClient) -> None:
    response = client.options(
        "/health",
        headers={"Origin": ALLOWED_ORIGIN, "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN


def test_cors_does_not_allow_other_origins(client: TestClient) -> None:
    response = client.options(
        "/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )

    assert "access-control-allow-origin" not in response.headers
