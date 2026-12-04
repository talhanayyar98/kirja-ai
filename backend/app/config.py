"""All backend configuration, loaded from environment variables in exactly one place.

Why one module: every other module receives typed, validated values from here, and a
missing or malformed variable fails at startup with a clear message instead of halfway
through a request. Settings are added here phase by phase, only when code uses them.
"""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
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

    # --- Knowledge base (Phase 4) ---

    # Required, with no default, for the same reason as LLM_MODEL: the model is a
    # deployment choice. It runs locally (sentence-transformers), so neither the guidance
    # pages nor, later, the user's questions are sent anywhere to be embedded.
    embedding_model: str

    # Text put in front of every query and every passage before embedding. The e5 family
    # was trained with these exact prefixes and retrieves worse without them (model card
    # of intfloat/multilingual-e5-base). Models trained without prefixes, such as BGE-M3,
    # need both set to an empty string.
    embedding_query_prefix: str = "query: "
    embedding_passage_prefix: str = "passage: "

    # Chunk size, in characters, and how much of the end of one chunk is repeated at the
    # start of the next when a section is too long for one chunk. See ADR-025.
    chunk_target_chars: int = Field(default=1200, gt=0)
    chunk_overlap_chars: int = Field(default=200, ge=0)

    # Sent with every request the ingester makes, so site owners can see who is fetching.
    # Whoever runs the ingester should add a way to contact them (a URL or an email).
    ingest_user_agent: str = "KirjeKnowledgeIngest/0.1 (non-commercial study project)"

    # The shortest gap between two requests to the same site. A longer Crawl-delay in the
    # site's robots.txt wins. 5 seconds is Migri's and DVV's published crawl delay, the
    # strictest among the reviewed sites, applied to all of them.
    ingest_min_delay_seconds: float = Field(default=5.0, ge=0)
    ingest_timeout_seconds: float = Field(default=30.0, gt=0)

    # --- Chat (Phase 5) ---

    # Lowest cosine similarity between a question and a knowledge-base chunk for the chunk
    # to be shown to the LLM. Calibrated for intfloat/multilingual-e5-base with
    # eval/measure_relevance_threshold.py: every answerable calibration question scored
    # 0.828 or more, every unrelated one 0.796 or less (ADR-030). Another embedding model
    # has its own scale, so changing EMBEDDING_MODEL means measuring this again.
    retrieval_min_similarity: float = Field(default=0.81, ge=-1, le=1)

    # How many chunks each search (vector and keyword) returns before they are fused.
    retrieval_candidates_per_search: int = Field(default=20, gt=0)

    # Most knowledge-base chunks given to the LLM for one question. Five chunks of up to
    # about 400 tokens keep the prompt small while covering a question that spans sections.
    chat_max_guidance_chunks: int = Field(default=5, gt=0)

    # Most earlier messages of the conversation sent along with a question. Older ones
    # are dropped: follow-up questions refer to the last few turns, and every message
    # sent costs tokens on every request.
    chat_max_history_messages: int = Field(default=6, ge=0)

    # --- Actions (Phase 6) ---

    # How many days before a deadline the calendar file's reminder fires (at 09:00 on
    # that day). 3 is the spec's default; 0 means on the day of the deadline itself.
    ics_reminder_days_before: int = Field(default=3, ge=0, le=60)

    # --- Hardening (Phase 9) ---

    # How many letters, questions and drafts one client may send per minute, together.
    rate_limit_per_minute: int = Field(default=10, gt=0)

    # LLM prices in USD per million tokens, for the cost estimate in the request log.
    # UPDATE THESE BY HAND when LLM_MODEL or the provider's prices change; nothing checks
    # them. The defaults are Claude Opus 5.5's, read on 2026-12-04 from
    # https://platform.claude.com/docs/en/about-claude/pricing
    llm_input_price_usd: float = Field(default=4.0, ge=0)
    llm_output_price_usd: float = Field(default=20.0, ge=0)

    @model_validator(mode="after")
    def overlap_is_smaller_than_chunk(self) -> Self:
        """Reject an overlap that would leave no room for new text in a chunk."""
        if self.chunk_overlap_chars >= self.chunk_target_chars:
            raise ValueError("CHUNK_OVERLAP_CHARS must be smaller than CHUNK_TARGET_CHARS")
        return self

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_comma_separated_origins(cls, value: object) -> object:
        """Turn 'http://a,http://b' into ['http://a', 'http://b']."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def origins_are_named(cls, value: list[str]) -> list[str]:
        """Reject "*": any website could then use this API through its visitors' browsers."""
        if "*" in value:
            raise ValueError("CORS_ORIGINS must list the allowed origins, not '*'")
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read from the environment once.

    Cached so every request sees the same values; tests replace it through FastAPI's
    dependency overrides or by clearing the cache.
    """
    return Settings()
