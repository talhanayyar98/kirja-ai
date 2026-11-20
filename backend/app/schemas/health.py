"""Response model for GET /health.

Lives in schemas/ like every other API contract, so it appears in the OpenAPI schema
and the frontend's generated types.
"""

from typing import Literal

from pydantic import BaseModel

DatabaseStatus = Literal["ok", "error"]


class HealthResponse(BaseModel):
    """Whether the API is up, and whether it can reach its database."""

    # "degraded" means the API process answers but a dependency it needs is down.
    status: Literal["ok", "degraded"]
    db: DatabaseStatus
