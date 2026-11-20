"""Shared pytest fixtures for the backend tests.

Tests never use a real database or the developer's backend/.env file: each test gets
explicit environment variables, and the database URL points at a port where nothing
listens, so connections are refused immediately.
"""

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app
from tests.constants import ALLOWED_ORIGIN, UNREACHABLE_DATABASE_URL


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    """Undo configure_logging() after each test so handlers don't leak between tests."""
    root_logger = logging.getLogger()
    saved_handlers = list(root_logger.handlers)
    saved_level = root_logger.level
    yield
    root_logger.handlers = saved_handlers
    root_logger.setLevel(saved_level)


@pytest.fixture
def test_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """Set the backend's required environment variables to safe test values."""
    # Run from an empty directory so a developer's backend/.env is never read.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", UNREACHABLE_DATABASE_URL)
    monkeypatch.setenv("CORS_ORIGINS", ALLOWED_ORIGIN)
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def app(test_environment: None) -> FastAPI:
    """A freshly built app, so tests can override its dependencies."""
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """A TestClient for the test's app."""
    with TestClient(app) as test_client:
        yield test_client
