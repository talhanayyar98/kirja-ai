"""Shared pytest fixtures for the backend tests.

Tests never use the real LLM or the developer's backend/.env file: each test gets explicit
environment variables, the database URL points at a port where nothing listens, and every
app built here uses a fake LLM provider.

The one exception is the opt-in `knowledge_db` fixture: SQL (full-text search, pgvector)
can only be tested against Postgres. Tests that use it are skipped unless
KIRJE_TEST_DATABASE_URL is set, and each one works in a temporary schema that is dropped
afterwards, so even the development database can be used without touching its data.
"""

import logging
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg import sql

from app.api.dependencies import get_llm_provider
from app.config import get_settings
from app.db.migrate import MIGRATIONS_DIR, apply_pending_migrations, discover_migrations
from tests.chat_fakes import FakeSearch
from tests.constants import (
    ALLOWED_ORIGIN,
    FAKE_ANTHROPIC_API_KEY,
    FAKE_EMBEDDING_MODEL,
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
    monkeypatch.setenv("EMBEDDING_MODEL", FAKE_EMBEDDING_MODEL)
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
def fake_search() -> FakeSearch:
    """The knowledge-base search of the test's app. Tests set its hits."""
    return FakeSearch()


@pytest.fixture
def app(test_environment: None, fake_llm: FakeLlmProvider, fake_search: FakeSearch) -> FastAPI:
    """A freshly built app, so tests can override its dependencies."""
    return build_app(fake_llm, fake_search)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """A TestClient for the test's app."""
    with TestClient(app) as test_client:
        yield test_client


TEST_DATABASE_URL_VARIABLE = "KIRJE_TEST_DATABASE_URL"


@pytest.fixture
def knowledge_db() -> Iterator[psycopg.Connection[tuple[Any, ...]]]:
    """An autocommit connection to a fresh, fully migrated schema, dropped after the test."""
    database_url = os.environ.get(TEST_DATABASE_URL_VARIABLE)
    if not database_url:
        pytest.skip(f"set {TEST_DATABASE_URL_VARIABLE} to run the database tests")

    schema = sql.Identifier(f"test_{uuid.uuid4().hex[:12]}")
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        try:
            # public stays on the path: that is where the vector extension's types live.
            connection.execute(sql.SQL("SET search_path TO {}, public").format(schema))
            apply_pending_migrations(connection, discover_migrations(MIGRATIONS_DIR))
            yield connection
        finally:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
