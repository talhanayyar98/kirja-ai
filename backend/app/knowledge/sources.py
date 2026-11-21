"""Loads and validates sources.yaml, the curated list of pages the knowledge base is built from.

A module of its own (the spec's file list has none) because the list is used by the
ingester and by tests, and a typo in it (an unknown organisation, an unsupported language,
a URL listed twice) should fail before a single request is made, not halfway through.
"""

from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SOURCES_FILE = Path(__file__).parent / "sources.yaml"

Language = Literal["fi", "en"]

# Postgres text-search config per page language. Finnish is heavily inflected
# ("jäännösvero", "jäännösveron", "jäännösveroa"), so keyword search only works if both
# the page and the query are stemmed with Finnish rules. Swedish ('swedish') is built in
# too and can be added here together with Swedish pages.
TEXT_SEARCH_CONFIGS: dict[Language, str] = {"fi": "finnish", "en": "english"}


class Organisation(BaseModel):
    """A site whose terms of use were reviewed, and how to find the content on its pages."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1)
    # None when the site publishes no terms for its text (Traficom); the licence field
    # then says so, rather than pointing at a page that is not a terms page.
    terms_url: str | None
    # Recorded so the licence and its attribution terms travel with the source list.
    licence: str = Field(min_length=1)
    # CSS selector of the element that holds the page's main text. Required per site
    # because every site lays out its pages differently; see ADR-024.
    content_selector: str = Field(min_length=1)
    # Site-specific boilerplate inside the content element (feedback widgets, hidden
    # screen-reader labels), removed before the text is read.
    remove_selectors: tuple[str, ...] = ()


class SourcePage(BaseModel):
    """One page to ingest."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    url: str
    organisation: str
    language: Language
    topics: tuple[str, ...] = Field(min_length=1)

    @field_validator("url")
    @classmethod
    def url_is_https(cls, value: str) -> str:
        """Only https URLs with a host: the fetcher never downgrades to plain HTTP."""
        parts = urlsplit(value)
        if parts.scheme != "https" or not parts.netloc:
            raise ValueError(f"{value!r} is not an https URL")
        return value


class SourceList(BaseModel):
    """The whole of sources.yaml."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    organisations: dict[str, Organisation]
    pages: tuple[SourcePage, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def pages_are_consistent(self) -> Self:
        """Every page names a known organisation, and no URL is listed twice."""
        seen: set[str] = set()
        for page in self.pages:
            if page.organisation not in self.organisations:
                raise ValueError(f"{page.url}: unknown organisation {page.organisation!r}")
            if page.url in seen:
                raise ValueError(f"{page.url} is listed twice")
            seen.add(page.url)
        return self

    def organisation_of(self, page: SourcePage) -> Organisation:
        """The organisation entry a page refers to (validated to exist)."""
        return self.organisations[page.organisation]

    def licences_by_name(self) -> dict[str, str]:
        """Organisation name (as stored with each page) -> licence, for citations.

        Looked up when a chunk is cited rather than stored with it, so a corrected
        licence string shows up without re-ingesting anything.
        """
        return {
            organisation.name: organisation.licence for organisation in self.organisations.values()
        }


def load_sources(path: Path = SOURCES_FILE) -> SourceList:
    """Read and validate a sources file. Raises pydantic.ValidationError if it is invalid."""
    with path.open(encoding="utf-8") as file:
        # safe_load builds only plain data (dicts, lists, strings), never Python objects.
        data = yaml.safe_load(file)
    return SourceList.model_validate(data)
