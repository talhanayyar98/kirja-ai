"""Apply the numbered plain-SQL migrations in app/db/migrations/, in order.

Run with: python -m app.db.migrate (the backend container does this before starting).

Why not Alembic: the spec asks for plain SQL migration files, the schema is small, and a
short runner is easier to read and defend than a migration framework. Each file runs in
its own transaction and is recorded in `schema_migrations`, so running this twice is a
no-op and a failed migration leaves no half-applied state.

Known limit: there is no lock, so two backend processes starting at the same moment could
race. This project runs one backend container, so that is acceptable for now.
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg

from app.config import get_settings
from app.db.session import connect
from app.logging_setup import configure_logging

# Named explicitly: under `python -m app.db.migrate`, __name__ would be "__main__".
logger = logging.getLogger("app.db.migrate")

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

# Four-digit zero-padded version, so sorting file names also sorts by version.
_FILENAME_PATTERN = re.compile(r"^(?P<version>\d{4})_[a-z0-9_]+\.sql$")

_CREATE_TRACKING_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version integer PRIMARY KEY,
    name text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now()
)
"""


@dataclass(frozen=True)
class Migration:
    """One migration file on disk."""

    version: int
    name: str
    path: Path


def discover_migrations(directory: Path) -> list[Migration]:
    """Return the migrations in `directory`, ordered by version.

    Raises ValueError for a badly named file or a duplicated version, because silently
    skipping or reordering a migration would corrupt the schema.
    """
    migrations = [_parse_migration_path(path) for path in sorted(directory.glob("*.sql"))]
    _reject_duplicate_versions(migrations)
    return migrations


def _parse_migration_path(path: Path) -> Migration:
    """Turn a file path like 0001_enable_pgvector.sql into a Migration."""
    match = _FILENAME_PATTERN.match(path.name)
    if match is None:
        raise ValueError(
            f"Migration file {path.name!r} must be named like '0001_short_description.sql'"
        )
    return Migration(version=int(match.group("version")), name=path.name, path=path)


def _reject_duplicate_versions(migrations: list[Migration]) -> None:
    """Raise ValueError if two files share a version number."""
    seen: dict[int, str] = {}
    for migration in migrations:
        if migration.version in seen:
            raise ValueError(
                f"Migrations {seen[migration.version]!r} and {migration.name!r} "
                f"share version {migration.version}"
            )
        seen[migration.version] = migration.name


def apply_pending_migrations(
    connection: psycopg.Connection[tuple[Any, ...]], migrations: list[Migration]
) -> list[str]:
    """Apply every migration not yet recorded, and return the names applied.

    Expects an autocommit connection, so that each `transaction()` block below is a real
    transaction of its own rather than a savepoint inside one long transaction.
    """
    connection.execute(_CREATE_TRACKING_TABLE)
    already_applied = _applied_versions(connection)

    newly_applied: list[str] = []
    for migration in migrations:
        if migration.version in already_applied:
            continue
        with connection.transaction():
            connection.execute(migration.path.read_text(encoding="utf-8"))
            connection.execute(
                "INSERT INTO schema_migrations (version, name) VALUES (%s, %s)",
                (migration.version, migration.name),
            )
        newly_applied.append(migration.name)
    return newly_applied


def _applied_versions(connection: psycopg.Connection[tuple[Any, ...]]) -> set[int]:
    """Return the versions already recorded in schema_migrations."""
    rows = connection.execute("SELECT version FROM schema_migrations").fetchall()
    return {int(row[0]) for row in rows}


def main() -> None:
    """Connect using the configured database and apply pending migrations."""
    settings = get_settings()
    configure_logging(settings.log_level)
    migrations = discover_migrations(MIGRATIONS_DIR)
    with connect(
        settings.database_url, settings.db_connect_timeout_seconds, autocommit=True
    ) as connection:
        applied = apply_pending_migrations(connection, migrations)
    logger.info("Migrations up to date", extra={"applied_now": applied})


if __name__ == "__main__":
    main()
