"""Tests for loading settings from environment variables."""

import pytest
from pydantic import ValidationError

from app.config import Settings
from tests.constants import FAKE_ANTHROPIC_API_KEY


@pytest.fixture(autouse=True)
def llm_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The LLM settings every Settings needs; tests below delete them where relevant."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_ANTHROPIC_API_KEY)
    monkeypatch.setenv("LLM_MODEL", "model-from-environment")
    monkeypatch.setenv("EMBEDDING_MODEL", "embedding-model-from-environment")


def test_cors_origins_are_read_as_a_comma_separated_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000, https://kirje.example")

    settings = Settings(_env_file=None)

    assert settings.cors_origins == ["http://localhost:3000", "https://kirje.example"]


def test_missing_database_url_fails_loudly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")

    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


def test_unknown_log_level_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("LOG_LEVEL", "LOUD")

    with pytest.raises(ValidationError, match="log_level"):
        Settings(_env_file=None)


@pytest.mark.parametrize("name", ["LLM_MODEL", "ANTHROPIC_API_KEY", "EMBEDDING_MODEL"])
def test_missing_model_setting_fails_loudly(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")
    monkeypatch.delenv(name)

    with pytest.raises(ValidationError, match=name.lower()):
        Settings(_env_file=None)


def test_model_id_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")

    settings = Settings(_env_file=None)

    assert settings.llm_model == "model-from-environment"


def test_api_key_is_hidden_from_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")

    settings = Settings(_env_file=None)

    assert FAKE_ANTHROPIC_API_KEY not in repr(settings)
    assert settings.anthropic_api_key.get_secret_value() == FAKE_ANTHROPIC_API_KEY


def test_embedding_model_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")

    settings = Settings(_env_file=None)

    assert settings.embedding_model == "embedding-model-from-environment"


def test_chunk_overlap_must_be_smaller_than_the_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("CHUNK_TARGET_CHARS", "500")
    monkeypatch.setenv("CHUNK_OVERLAP_CHARS", "500")

    with pytest.raises(ValidationError, match="CHUNK_OVERLAP_CHARS must be smaller"):
        Settings(_env_file=None)


def test_empty_embedding_prefixes_are_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    # Models trained without prefixes (BGE-M3) need them switched off.
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("EMBEDDING_QUERY_PREFIX", "")
    monkeypatch.setenv("EMBEDDING_PASSAGE_PREFIX", "")

    settings = Settings(_env_file=None)

    assert settings.embedding_query_prefix == ""
    assert settings.embedding_passage_prefix == ""


def test_the_calendar_reminder_defaults_to_three_days(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")

    assert Settings(_env_file=None).ics_reminder_days_before == 3


@pytest.mark.parametrize("value", ["-1", "61", "three"])
def test_an_invalid_calendar_reminder_is_rejected(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("ICS_REMINDER_DAYS_BEFORE", value)

    with pytest.raises(ValidationError, match="ics_reminder_days_before"):
        Settings(_env_file=None)


def test_cors_wildcard_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@localhost/db")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000,*")

    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(_env_file=None)
