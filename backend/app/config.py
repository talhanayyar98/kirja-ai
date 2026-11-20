"""All backend configuration, loaded from environment variables in exactly one place.

Why one module: every other module receives typed, validated values from here, and a
missing or malformed variable fails at startup with a clear message instead of halfway
through a request. Settings are added here phase by phase, only when code uses them.
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class Settings(BaseSettings):
    """Typed view of the backend's environment variables."""

    # A local backend/.env is read for convenience when running outside Docker. Real
    # environment variables always win over the file. Unknown keys in the file raise an
    # error (pydantic-settings' default), so a typo in .env fails loudly.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Required: no default, because a silently wrong database is worse than not starting.
    database_url: str

    # Browser origins allowed to call the API. Required so CORS is always an explicit
    # decision. Written comma-separated in the environment; NoDecode stops
    # pydantic-settings from trying to parse the value as JSON first.
    cors_origins: Annotated[list[str], NoDecode]

    log_level: LogLevel = "INFO"

    # Short on purpose: /health should answer quickly even when the database is down.
    db_connect_timeout_seconds: int = 2

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_comma_separated_origins(cls, value: object) -> object:
        """Turn 'http://a,http://b' into ['http://a', 'http://b']."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read from the environment once.

    Cached so every request sees the same values; tests replace it through FastAPI's
    dependency overrides or by clearing the cache.
    """
    return Settings()
