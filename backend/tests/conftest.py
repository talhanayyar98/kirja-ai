"""Shared pytest fixtures for the backend tests.

Tests never use a real database, the real LLM, or the developer's backend/.env file: each
test gets explicit environment variables, the database URL points at a port where nothing
listens, and every app built here uses a fake LLM provider.
"""

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.letters import get_llm_provider
from app.config import get_settings
from tests.constants import (
    ALLOWED_ORIGIN,
    FAKE_ANTHROPIC_API_KEY,
    FAKE_LLM_MODEL,
    UNREACHABLE_ANTHROPIC_BASE_URL,
    UNREACHABLE_DATABASE_URL,
)
from tests.llm_fakes import FakeLlmProvider, build_app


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
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_ANTHROPIC_API_KEY)
    monkeypatch.setenv("LLM_MODEL", FAKE_LLM_MODEL)
    # Read by the SDK itself: a safety net in case a test ever builds the real provider.
    monkeypatch.setenv("ANTHROPIC_BASE_URL", UNREACHABLE_ANTHROPIC_BASE_URL)
    get_settings.cache_clear()
    get_llm_provider.cache_clear()
    yield
    get_settings.cache_clear()
    get_llm_provider.cache_clear()


@pytest.fixture
def fake_llm() -> FakeLlmProvider:
    """The LLM provider of the test's app. Tests set its answers and inspect its calls."""
    return FakeLlmProvider()


@pytest.fixture
def app(test_environment: None, fake_llm: FakeLlmProvider) -> FastAPI:
    """A freshly built app, so tests can override its dependencies."""
    return build_app(fake_llm)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """A TestClient for the test's app."""
    with TestClient(app) as test_client:
        yield test_client
