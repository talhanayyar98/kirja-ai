"""FastAPI application factory: configures logging, middleware and the routers.

Run with: uvicorn app.main:create_app --factory
A factory (instead of a module-level `app`) means importing this module has no side
effects, so tests and the OpenAPI export build the app only when they need it.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import actions, chat, health, letters
from app.api.body_size_limit import BodySizeLimitMiddleware
from app.api.dependencies import get_embedder, get_redactor
from app.api.rate_limit import RateLimitMiddleware
from app.api.request_log import RequestLogMiddleware
from app.config import get_settings
from app.logging_setup import configure_logging

# Room for the multipart framing around the file (boundaries, part headers) and small
# form fields, on top of the file size limit itself.
MULTIPART_OVERHEAD_BYTES = 64 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load the spaCy name model and the embedding model at startup.

    A missing model then stops the server immediately with a clear error, instead of
    failing the first upload or question, and the first user does not wait seconds for
    it to load. A dependency that a test has overridden is called through its override,
    so tests never load the real embedding model.
    """
    for dependency in (get_redactor, get_embedder):
        app.dependency_overrides.get(dependency, dependency)()
    yield


def create_app() -> FastAPI:
    """Build the FastAPI app from the current settings."""
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="Kirje API",
        version="0.1.0",
        description="Explains official Finnish letters with grounded, cited answers.",
        lifespan=lifespan,
    )
    # Middleware added later wraps middleware added earlier, so CORS (added last) is the
    # outermost layer: even a 413 or 429 from the limits below carries CORS headers, and the
    # browser can show its message. The request log comes next, so it sees those refusals.
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_body_bytes=settings.max_upload_bytes + MULTIPART_OVERHEAD_BYTES,
    )
    app.add_middleware(RateLimitMiddleware, max_requests=settings.rate_limit_per_minute)
    app.add_middleware(
        RequestLogMiddleware,
        input_price_usd=settings.llm_input_price_usd,
        output_price_usd=settings.llm_output_price_usd,
    )
    # Only the configured frontend origins may call the API from a browser, and only
    # with the methods and headers the frontend actually uses.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.include_router(health.router)
    app.include_router(letters.router)
    app.include_router(chat.router)
    app.include_router(actions.router)
    return app
