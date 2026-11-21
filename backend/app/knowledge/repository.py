"""All SQL for knowledge-base pages and chunks lives here.

Keeping every query in one module means the whole database contract of the knowledge base
can be read in one place, and the retrieval modules contain only search logic.

Vectors are passed to Postgres in pgvector's text form ('[0.1,0.2,...]') and cast with
::vector, which avoids an extra adapter library for one data type.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import psycopg

Connection = psycopg.Connection[tuple[Any, ...]]


@dataclass(frozen=True)
class PageRecord:
    """A page as stored in knowledge_pages."""

    url: str
    organisation: str
    language: str
    topics: tuple[str, ...]
    title: str
    content_hash: str
    embedding_model: str
    fetched_at: datetime


@dataclass(frozen=True)
class ChunkRecord:
    """A chunk to store, with its embedding."""

    position: int
    heading_path: str
    text: str
    embedding: list[float]


@dataclass(frozen=True)
class ChunkHit:
    """A chunk found by a search, with what a citation needs and the search's own score."""

    chunk_id: int
    url: str
    organisation: str
    title: str
    heading_path: str
    language: str
    text: str
    fetched_at: datetime
    # Cosine similarity (-1 to 1) for vector search, ts_rank_cd for keyword search. The
    # two are not comparable, which is why hybrid search fuses ranks instead (ADR-027).
    score: float


_HIT_COLUMNS = """
    c.chunk_id, c.url, p.organisation, p.title, c.heading_path, p.language, c.text,
    p.fetched_at
"""


def stored_content_hash(connection: Connection, url: str) -> str | None:
    """The content hash stored for a page, or None if the page is not stored."""
    row = connection.execute(
        "SELECT content_hash FROM knowledge_pages WHERE url = %s", (url,)
    ).fetchone()
    return None if row is None else str(row[0])


def mark_page_fetched(connection: Connection, url: str, fetched_at: datetime) -> None:
    """Record that an unchanged page was fetched again, so its fetched_at stays current."""
    connection.execute(
        "UPDATE knowledge_pages SET fetched_at = %s WHERE url = %s", (fetched_at, url)
    )


def replace_page(
    connection: Connection, page: PageRecord, ts_config: str, chunks: list[ChunkRecord]
) -> None:
    """Store a page and its chunks, replacing whatever was stored for its URL before.

    One transaction: a search never sees a page with half of its new chunks, and a failure
    leaves the old version in place.
    """
    with connection.transaction():
        _upsert_page(connection, page)
        connection.execute("DELETE FROM knowledge_chunks WHERE url = %s", (page.url,))
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO knowledge_chunks
                    (url, position, heading_path, text, ts_config, embedding)
                VALUES (%s, %s, %s, %s, %s::regconfig, %s::vector)
                """,
                [
                    (
                        page.url,
                        chunk.position,
                        chunk.heading_path,
                        chunk.text,
                        ts_config,
                        vector_literal(chunk.embedding),
                    )
                    for chunk in chunks
                ],
            )


def delete_pages_except(connection: Connection, urls_to_keep: list[str]) -> list[str]:
    """Delete pages (and, by cascade, their chunks) not in `urls_to_keep`; return their URLs.

    Removing a page from sources.yaml removes it from the knowledge base on the next run.
    """
    rows = connection.execute(
        "DELETE FROM knowledge_pages WHERE NOT (url = ANY(%s)) RETURNING url", (urls_to_keep,)
    ).fetchall()
    return sorted(str(row[0]) for row in rows)


def nearest_chunks(
    connection: Connection, query_embedding: list[float], embedding_model: str, limit: int
) -> list[ChunkHit]:
    """The chunks closest to the query vector by cosine distance, closest first.

    Only chunks embedded with the same model are compared: vectors from different models
    live in different spaces (and may differ in length). No index is used; see ADR-026.
    """
    rows = connection.execute(
        f"""
        SELECT {_HIT_COLUMNS}, 1 - (c.embedding <=> %(query)s::vector) AS similarity
        FROM knowledge_chunks AS c
        JOIN knowledge_pages AS p ON p.url = c.url
        WHERE p.embedding_model = %(model)s
        ORDER BY c.embedding <=> %(query)s::vector, c.chunk_id
        LIMIT %(limit)s
        """,  # noqa: S608 (only the fixed column list is interpolated; values are parameters)
        {"query": vector_literal(query_embedding), "model": embedding_model, "limit": limit},
    ).fetchall()
    return [_hit_from_row(row) for row in rows]


def keyword_chunks(connection: Connection, websearch_query: str, limit: int) -> list[ChunkHit]:
    """Chunks matching a websearch_to_tsquery query, best ts_rank_cd first.

    The query is parsed with each chunk's own text-search config, so a Finnish chunk is
    matched against Finnish stems of the query and an English chunk against English stems.
    """
    rows = connection.execute(
        f"""
        SELECT {_HIT_COLUMNS}, ts_rank_cd(c.tsv, query) AS rank
        FROM knowledge_chunks AS c
        JOIN knowledge_pages AS p ON p.url = c.url
        CROSS JOIN LATERAL websearch_to_tsquery(c.ts_config, %(query)s) AS query
        WHERE c.tsv @@ query
        ORDER BY rank DESC, c.chunk_id
        LIMIT %(limit)s
        """,  # noqa: S608 (only the fixed column list is interpolated; values are parameters)
        {"query": websearch_query, "limit": limit},
    ).fetchall()
    return [_hit_from_row(row) for row in rows]


def count_chunks(connection: Connection) -> int:
    """How many chunks are stored."""
    row = connection.execute("SELECT count(*) FROM knowledge_chunks").fetchone()
    return 0 if row is None else int(row[0])


def vector_literal(vector: list[float]) -> str:
    """A vector in pgvector's text input format, e.g. '[0.1,-0.2,0.3]'."""
    return "[" + ",".join(repr(float(value)) for value in vector) + "]"


def _upsert_page(connection: Connection, page: PageRecord) -> None:
    """Insert the page row, or update it if the URL is already stored."""
    connection.execute(
        """
        INSERT INTO knowledge_pages
            (url, organisation, language, topics, title, content_hash, embedding_model,
             fetched_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (url) DO UPDATE SET
            organisation = EXCLUDED.organisation,
            language = EXCLUDED.language,
            topics = EXCLUDED.topics,
            title = EXCLUDED.title,
            content_hash = EXCLUDED.content_hash,
            embedding_model = EXCLUDED.embedding_model,
            fetched_at = EXCLUDED.fetched_at
        """,
        (
            page.url,
            page.organisation,
            page.language,
            list(page.topics),
            page.title,
            page.content_hash,
            page.embedding_model,
            page.fetched_at,
        ),
    )


def _hit_from_row(row: tuple[Any, ...]) -> ChunkHit:
    """Build a ChunkHit from a row of _HIT_COLUMNS followed by the score."""
    chunk_id, url, organisation, title, heading_path, language, text, fetched_at, score = row
    return ChunkHit(
        chunk_id=int(chunk_id),
        url=str(url),
        organisation=str(organisation),
        title=str(title),
        heading_path=str(heading_path),
        language=str(language),
        text=str(text),
        fetched_at=fetched_at,
        score=float(score),
    )
