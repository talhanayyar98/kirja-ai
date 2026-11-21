"""All backend configuration, loaded from environment variables in exactly one place.

Why one module: every other module receives typed, validated values from here, and a
missing or malformed variable fails at startup with a clear message instead of halfway
through a request. Settings are added here phase by phase, only when code uses them.
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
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

    # --- Letter intake (Phase 1) ---

    # Largest accepted letter file, in bytes. Enforced on the request's Content-Length
    # before the upload is parsed (see api/body_size_limit.py), and again on the file.
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, gt=0)

    # Official letters are a few pages long. The cap bounds OCR time for one request.
    max_pdf_pages: int = Field(default=10, gt=0)

    # Mean Tesseract word confidence (0-100) below which a page gets a "text may be
    # unreliable" warning. Calibrated on the fictional fixtures: clean scans and photos
    # scored 92-95, deliberately degraded photos 62-81, so 85 separates the groups.
    # Confidence is only a proxy for correctness; see ADR-009 in docs/ARCHITECTURE.md.
    ocr_low_confidence_threshold: float = Field(default=85.0, ge=0, le=100)

    # Upper bound for one Tesseract run, so a pathological image cannot hold a worker.
    ocr_timeout_seconds: int = Field(default=60, gt=0)

    # --- Structured extraction (Phase 3) ---

    # Required, with no default: the model ID is chosen by whoever runs the app and is
    # never written into the code, and analysis cannot work without a key. SecretStr
    # keeps the key out of reprs, tracebacks and validation errors.
    anthropic_api_key: SecretStr
    llm_model: str

    # Upper bound for one LLM response, including any reasoning the model does before it
    # answers. The extraction itself is far shorter; a response that hits the cap is
    # treated as an error rather than parsed half-finished.
    llm_max_output_tokens: int = Field(default=16000, gt=0)

    # Per attempt. The SDK retries failed requests twice by default, so a request can
    # wait up to three times this long before the user sees an error.
    llm_timeout_seconds: float = Field(default=120.0, gt=0)

    # Lowest rapidfuzz similarity (0-100) at which a quote from the LLM counts as found
    # in the letter when it is not found exactly. See ADR-019 for how 90 was chosen.
    grounding_min_similarity: float = Field(default=90.0, ge=0, le=100)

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
