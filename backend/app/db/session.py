"""Database connections for the backend.

Every connection is short-lived: the health check, each knowledge-base search
(api/dependencies.py), the ingester and the migration runner open one and close it when
done. No pool, because a search is followed by an LLM call that takes seconds, next to
which the few milliseconds of connecting do not matter. We use psycopg with plain SQL
(no ORM) so every query the app runs is visible and easy to explain.
"""

import logging
from typing import Any

import psycopg

logger = logging.getLogger(__name__)


def connect(
    database_url: str, timeout_seconds: int, *, autocommit: bool = False
) -> psycopg.Connection[tuple[Any, ...]]:
    """Open a new connection, giving up after `timeout_seconds`."""
    return psycopg.connect(database_url, connect_timeout=timeout_seconds, autocommit=autocommit)


def database_is_reachable(database_url: str, timeout_seconds: int) -> bool:
    """Return True if the database accepts a connection and answers `SELECT 1`.

    A failure is logged with its reason and reported as False instead of raised: the
    health endpoint's job is to report which dependency is down, not to crash.
    """
    try:
        with connect(database_url, timeout_seconds) as connection:
            connection.execute("SELECT 1")
    except psycopg.Error as error:
        # psycopg's message names the host and the reason (refused, auth failed, ...) but
        # never the password, so it is safe to log.
        logger.error("Database health check failed", extra={"error": str(error)})
        return False
    return True
