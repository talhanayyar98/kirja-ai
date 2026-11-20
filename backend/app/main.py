"""FastAPI application factory: configures logging and CORS, and registers the routers.

Run with: uvicorn app.main:create_app --factory
A factory (instead of a module-level `app`) means importing this module has no side
effects, so tests and the OpenAPI export build the app only when they need it.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health
from app.config import get_settings
from app.logging_setup import configure_logging


def create_app() -> FastAPI:
    """Build the FastAPI app from the current settings."""
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="Kirje API",
        version="0.1.0",
        description="Explains official Finnish letters with grounded, cited answers.",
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
    return app
