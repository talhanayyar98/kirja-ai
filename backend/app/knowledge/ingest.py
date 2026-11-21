"""CLI entry point for knowledge-base ingestion: python -m app.knowledge.ingest (make ingest).

For every page in sources.yaml: fetch it politely, clean it, chunk it, embed the chunks
and store them. Plain sequential Python on purpose: each step is a method call that can be
read top to bottom, with no framework in between.

Re-running is idempotent (ADR-026). Each page's content hash covers everything that
shapes its stored rows: the cleaned text, its metadata, the chunk settings, and the
embedding model and prefixes. If the hash is unchanged, the page is not re-embedded; only
its fetched_at is updated. If anything changed, its chunks are replaced in one
transaction. Pages removed from sources.yaml are deleted.

A page that fails (network, robots.txt, layout change) is reported and its previously
stored version is kept. The run continues with the other pages and exits with status 1
at the end, so a failure is never silent.
"""

import hashlib
import json
import logging
import sys
from dataclasses import asdict, dataclass, field
from enum import StrEnum

import httpx

from app.config import Settings, get_settings
from app.db.session import connect
from app.knowledge import repository
from app.knowledge.chunker import Chunk, chunk_page
from app.knowledge.cleaner import CleaningError, CleanPage, clean_html
from app.knowledge.embedder import SentenceTransformerEmbedder, TextEmbedder, passage_text
from app.knowledge.fetcher import FetchedPage, FetchError, PoliteFetcher
from app.knowledge.sources import TEXT_SEARCH_CONFIGS, SourceList, SourcePage, load_sources
from app.logging_setup import configure_logging

# Named explicitly: under `python -m`, __name__ would be "__main__".
logger = logging.getLogger("app.knowledge.ingest")


class PageOutcome(StrEnum):
    """What happened to one page in a run."""

    ADDED = "added"
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    FAILED = "failed"


@dataclass(frozen=True)
class ChunkingSettings:
    """The settings that shape chunks; part of every page's content hash."""

    target_chars: int
    overlap_chars: int


@dataclass
class IngestReport:
    """Totals for one run, printed at the end."""

    outcomes: dict[str, PageOutcome] = field(default_factory=dict)
    failures: dict[str, str] = field(default_factory=dict)
    removed: list[str] = field(default_factory=list)
    chunk_count: int = 0
    # Newly embedded chunks longer than the model's token limit: the model ignores the
    # rest of such a chunk, so this should be 0. See ADR-025.
    truncated_chunks: int = 0
    longest_chunk_tokens: int = 0

    def count(self, outcome: PageOutcome) -> int:
        """How many pages had this outcome."""
        return sum(1 for value in self.outcomes.values() if value == outcome)


@dataclass(frozen=True)
class PreparedPage:
    """A page after cleaning and chunking, before embedding."""

    source: SourcePage
    fetched: FetchedPage
    clean: CleanPage
    chunks: list[Chunk]
    content_hash: str


class Ingester:
    """Runs one ingestion. Tests build it with a fake fetcher transport and a fake embedder."""

    def __init__(
        self,
        connection: repository.Connection,
        sources: SourceList,
        fetcher: PoliteFetcher,
        embedder: TextEmbedder,
        chunking: ChunkingSettings,
    ) -> None:
        """Everything a run needs, passed in so nothing is read from globals."""
        self._connection = connection
        self._sources = sources
        self._fetcher = fetcher
        self._embedder = embedder
        self._chunking = chunking
        self._report = IngestReport()

    def run(self) -> IngestReport:
        """Bring the knowledge base in line with the source list and report what changed."""
        for source in self._sources.pages:
            outcome = self._ingest_page_reporting_failure(source)
            self._report.outcomes[source.url] = outcome
            logger.info("Page done", extra={"url": source.url, "outcome": outcome.value})

        self._report.removed = repository.delete_pages_except(
            self._connection, [source.url for source in self._sources.pages]
        )
        self._report.chunk_count = repository.count_chunks(self._connection)
        return self._report

    def _ingest_page_reporting_failure(self, source: SourcePage) -> PageOutcome:
        """Ingest one page; a fetch or cleaning failure is recorded, not raised.

        Only these two expected failures are caught. A database or model error is a fault
        of this system rather than of one page, so it stops the run.
        """
        try:
            return self._ingest_page(source)
        except (FetchError, CleaningError) as error:
            logger.error("Page failed", extra={"url": source.url, "error": str(error)})
            self._report.failures[source.url] = str(error)
            return PageOutcome.FAILED

    def _ingest_page(self, source: SourcePage) -> PageOutcome:
        """Fetch, clean and chunk one page; embed and store it only if it changed."""
        prepared = self._prepare_page(source)
        stored_hash = repository.stored_content_hash(self._connection, source.url)
        if stored_hash == prepared.content_hash:
            repository.mark_page_fetched(self._connection, source.url, prepared.fetched.fetched_at)
            return PageOutcome.UNCHANGED

        self._store(prepared)
        return PageOutcome.ADDED if stored_hash is None else PageOutcome.UPDATED

    def _prepare_page(self, source: SourcePage) -> PreparedPage:
        """Fetch, clean and chunk a page, and compute its content hash."""
        organisation = self._sources.organisation_of(source)
        fetched = self._fetcher.fetch(source.url)
        clean = clean_html(
            fetched.html, organisation.content_selector, organisation.remove_selectors
        )
        chunks = chunk_page(clean, self._chunking.target_chars, self._chunking.overlap_chars)
        return PreparedPage(
            source=source,
            fetched=fetched,
            clean=clean,
            chunks=chunks,
            content_hash=self._content_hash(source, clean),
        )

    def _store(self, prepared: PreparedPage) -> None:
        """Embed a page's chunks and replace its stored version with them."""
        passages = [passage_text(chunk.heading_path, chunk.text) for chunk in prepared.chunks]
        self._record_token_counts(passages)
        embeddings = self._embedder.embed_passages(passages)
        chunk_records = [
            repository.ChunkRecord(
                position=chunk.position,
                heading_path=chunk.heading_path,
                text=chunk.text,
                embedding=embedding,
            )
            for chunk, embedding in zip(prepared.chunks, embeddings, strict=True)
        ]
        repository.replace_page(
            self._connection,
            self._page_record(prepared),
            ts_config=TEXT_SEARCH_CONFIGS[prepared.source.language],
            chunks=chunk_records,
        )

    def _record_token_counts(self, passages: list[str]) -> None:
        """Count passages the model would cut off, so the chunk size can be checked."""
        for passage in passages:
            tokens = self._embedder.count_passage_tokens(passage)
            self._report.longest_chunk_tokens = max(self._report.longest_chunk_tokens, tokens)
            if tokens > self._embedder.max_tokens:
                self._report.truncated_chunks += 1

    def _content_hash(self, source: SourcePage, clean: CleanPage) -> str:
        """SHA-256 over everything that shapes the stored rows, except the fetch time.

        Taken over the cleaned text, not the raw HTML: raw HTML changes on every request
        (session tokens, cache-busting asset names), which would re-embed every page on
        every run.
        """
        hashed = {
            "source": source.model_dump(mode="json"),
            "organisation": self._sources.organisation_of(source).name,
            "page": asdict(clean),
            "chunking": asdict(self._chunking),
            "embedder": self._embedder.fingerprint,
            "passage_format": passage_text("{heading_path}", "{text}"),
        }
        # sort_keys and fixed separators: the same data always serialises to the same bytes.
        serialized = json.dumps(hashed, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def _page_record(self, prepared: PreparedPage) -> repository.PageRecord:
        """The knowledge_pages row for a prepared page."""
        return repository.PageRecord(
            url=prepared.source.url,
            organisation=self._sources.organisation_of(prepared.source).name,
            language=prepared.source.language,
            topics=prepared.source.topics,
            title=prepared.clean.title,
            content_hash=prepared.content_hash,
            embedding_model=self._embedder.model_name,
            fetched_at=prepared.fetched.fetched_at,
        )


def format_report(report: IngestReport, max_tokens: int) -> str:
    """A short human-readable summary of a run."""
    lines = [
        f"Pages: {report.count(PageOutcome.ADDED)} added, "
        f"{report.count(PageOutcome.UPDATED)} updated, "
        f"{report.count(PageOutcome.UNCHANGED)} unchanged, "
        f"{report.count(PageOutcome.FAILED)} failed, {len(report.removed)} removed. "
        f"Chunks stored: {report.chunk_count}.",
        f"Newly embedded chunks over the model's {max_tokens}-token limit: "
        f"{report.truncated_chunks} (longest: {report.longest_chunk_tokens} tokens).",
    ]
    lines += [f"FAILED {url}: {error}" for url, error in report.failures.items()]
    lines += [f"Removed (no longer in sources.yaml): {url}" for url in report.removed]
    return "\n".join(lines)


def main() -> int:
    """Run a full ingestion with the configured settings; return the exit status."""
    settings = get_settings()
    configure_logging(settings.log_level)
    sources = load_sources()
    embedder = SentenceTransformerEmbedder.from_settings(settings)
    chunking = ChunkingSettings(
        target_chars=settings.chunk_target_chars, overlap_chars=settings.chunk_overlap_chars
    )
    # autocommit: each page's replace_page() is then a transaction of its own, so one
    # page's failure never rolls back the pages stored before it.
    with (
        _http_client(settings) as client,
        connect(
            settings.database_url, settings.db_connect_timeout_seconds, autocommit=True
        ) as connection,
    ):
        fetcher = PoliteFetcher(
            client,
            user_agent=settings.ingest_user_agent,
            min_delay_seconds=settings.ingest_min_delay_seconds,
        )
        report = Ingester(connection, sources, fetcher, embedder, chunking).run()
    print(format_report(report, embedder.max_tokens))
    return 1 if report.failures else 0


def _http_client(settings: Settings) -> httpx.Client:
    """An HTTP client that follows redirects; the fetcher rejects those to another site."""
    return httpx.Client(follow_redirects=True, timeout=settings.ingest_timeout_seconds)


if __name__ == "__main__":
    sys.exit(main())
