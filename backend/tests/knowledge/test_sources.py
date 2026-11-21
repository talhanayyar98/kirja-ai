"""Tests for loading and validating sources.yaml."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.knowledge.sources import TEXT_SEARCH_CONFIGS, load_sources

VALID_ORGANISATION = """
organisations:
  guide:
    name: Guide
    terms_url: https://guide.example/terms
    licence: CC BY 4.0
    content_selector: main
"""


def write_sources(tmp_path: Path, pages: str) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(VALID_ORGANISATION + pages, encoding="utf-8")
    return path


def test_bundled_source_list_is_valid() -> None:
    sources = load_sources()

    assert 20 <= len(sources.pages) <= 40
    assert {page.language for page in sources.pages} <= set(TEXT_SEARCH_CONFIGS)


def test_bundled_source_list_only_uses_reviewed_sites() -> None:
    # Kela, Migri and Traficom were reviewed and left out (see sources.yaml); adding one
    # must be a deliberate change to this test too.
    sources = load_sources()

    hosts = {page.url.split("/")[2] for page in sources.pages}
    assert hosts == {"infofinland.fi", "www.vero.fi"}


def test_valid_file_is_loaded(tmp_path: Path) -> None:
    path = write_sources(
        tmp_path,
        """
pages:
  - url: https://guide.example/en/tax
    organisation: guide
    language: en
    topics: [tax]
""",
    )

    sources = load_sources(path)

    assert sources.pages[0].url == "https://guide.example/en/tax"
    assert sources.organisation_of(sources.pages[0]).name == "Guide"


def test_unknown_organisation_is_rejected(tmp_path: Path) -> None:
    path = write_sources(
        tmp_path,
        """
pages:
  - url: https://guide.example/en/tax
    organisation: nobody
    language: en
    topics: [tax]
""",
    )

    with pytest.raises(ValidationError, match="unknown organisation 'nobody'"):
        load_sources(path)


def test_duplicate_url_is_rejected(tmp_path: Path) -> None:
    page = """
  - url: https://guide.example/en/tax
    organisation: guide
    language: en
    topics: [tax]
"""
    path = write_sources(tmp_path, "pages:" + page + page)

    with pytest.raises(ValidationError, match="listed twice"):
        load_sources(path)


def test_unsupported_language_is_rejected(tmp_path: Path) -> None:
    path = write_sources(
        tmp_path,
        """
pages:
  - url: https://guide.example/sv/skatt
    organisation: guide
    language: sv
    topics: [tax]
""",
    )

    with pytest.raises(ValidationError, match="language"):
        load_sources(path)


def test_plain_http_url_is_rejected(tmp_path: Path) -> None:
    path = write_sources(
        tmp_path,
        """
pages:
  - url: http://guide.example/en/tax
    organisation: guide
    language: en
    topics: [tax]
""",
    )

    with pytest.raises(ValidationError, match="not an https URL"):
        load_sources(path)


def test_misspelled_field_is_rejected(tmp_path: Path) -> None:
    path = write_sources(
        tmp_path,
        """
pages:
  - url: https://guide.example/en/tax
    organisation: guide
    langauge: en
    topics: [tax]
""",
    )

    with pytest.raises(ValidationError, match="langauge"):
        load_sources(path)
