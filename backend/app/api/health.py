"""GET /health: reports whether the API is running and can reach the database.

HTTP layer only: it asks db/session.py for the database state and shapes the response.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.db.session import database_is_reachable
from app.schemas.health import DatabaseStatus, HealthResponse

router = APIRouter(tags=["health"])


def get_database_status(settings: Annotated[Settings, Depends(get_settings)]) -> DatabaseStatus:
    """Check the database. A separate dependency so tests can replace it."""
    reachable = database_is_reachable(settings.database_url, settings.db_connect_timeout_seconds)
    return "ok" if reachable else "error"


# Always HTTP 200, with the state in the body. The request itself succeeded, and the
# frontend can then show *which* part is down. A load balancer's readiness probe would
# want a 503 instead; that is a Phase 9 deployment concern.
# A plain `def` (not `async def`): FastAPI runs it in a worker thread, so the blocking
# psycopg call does not stall the event loop.
@router.get("/health", operation_id="getHealth")
def health(db_status: Annotated[DatabaseStatus, Depends(get_database_status)]) -> HealthResponse:
    """Return overall status and database status."""
    overall_status = "ok" if db_status == "ok" else "degraded"
    return HealthResponse(status=overall_status, db=db_status)
