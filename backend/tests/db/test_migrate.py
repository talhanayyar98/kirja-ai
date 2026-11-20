"""Tests for finding and ordering migration files.

Applying migrations needs a real Postgres; that path is exercised every time the backend
container starts (see the Phase 0 notes in README.md).
"""

from pathlib import Path

import pytest

from app.db.migrate import MIGRATIONS_DIR, discover_migrations


def test_migrations_are_returned_in_version_order(tmp_path: Path) -> None:
    (tmp_path / "0002_add_chunks.sql").write_text("SELECT 2;")
    (tmp_path / "0001_enable_pgvector.sql").write_text("SELECT 1;")

    migrations = discover_migrations(tmp_path)

    assert [migration.version for migration in migrations] == [1, 2]
    assert migrations[0].name == "0001_enable_pgvector.sql"


def test_badly_named_migration_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "add_chunks.sql").write_text("SELECT 1;")

    with pytest.raises(ValueError, match="must be named like"):
        discover_migrations(tmp_path)


def test_duplicate_versions_are_rejected(tmp_path: Path) -> None:
    (tmp_path / "0001_first.sql").write_text("SELECT 1;")
    (tmp_path / "0001_second.sql").write_text("SELECT 1;")

    with pytest.raises(ValueError, match="share version 1"):
        discover_migrations(tmp_path)


def test_bundled_migrations_are_valid() -> None:
    migrations = discover_migrations(MIGRATIONS_DIR)

    assert migrations[0].name == "0001_enable_pgvector.sql"
