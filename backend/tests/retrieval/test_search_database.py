"""Tests for vector, keyword and hybrid search against Postgres.

These use the opt-in `knowledge_db` fixture (see conftest.py): they are skipped unless
KIRJE_TEST_DATABASE_URL is set.
"""

from datetime import UTC, datetime
from typing import Any

import psycopg
import pytest

from app.knowledge import repository
from app.knowledge.embedder import passage_text
from app.retrieval.hybrid import hybrid_search
from app.retrieval.keyword_search import keyword_search
from app.retrieval.vector_search import vector_search
from tests.knowledge_fakes import FakeEmbedder

Connection = psycopg.Connection[tuple[Any, ...]]

FINNISH_URL = "https://guide.example/fi/jaannosvero"
ENGLISH_URL = "https://guide.example/en/housing"


def store(
    connection: Connection,
    url: str,
    language: str,
    ts_config: str,
    chunks: list[tuple[str, str]],
    embedder: FakeEmbedder,
) -> None:
    """Store a page with (heading_path, text) chunks, embedded by `embedder`."""
    embeddings = embedder.embed_passages([passage_text(path, text) for path, text in chunks])
    repository.replace_page(
        connection,
        repository.PageRecord(
            url=url,
            organisation="Guide",
            language=language,
            topics=("test",),
            title=chunks[0][0],
            content_hash="hash",
            embedding_model=embedder.model_name,
            fetched_at=datetime(2026, 11, 21, tzinfo=UTC),
        ),
        ts_config=ts_config,
        chunks=[
            repository.ChunkRecord(
                position=position, heading_path=path, text=text, embedding=embedding
            )
            for position, ((path, text), embedding) in enumerate(
                zip(chunks, embeddings, strict=True)
            )
        ],
    )


def fill(connection: Connection, embedder: FakeEmbedder) -> None:
    store(
        connection,
        FINNISH_URL,
        "fi",
        "finnish",
        [
            ("Jäännösvero", "Jäännösveron eräpäivät näet verotuspäätöksestä."),
            ("Jäännösvero > Korko", "Myöhästyneelle maksulle lasketaan viivästyskorkoa."),
        ],
        embedder,
    )
    store(
        connection,
        ENGLISH_URL,
        "en",
        "english",
        [("Housing company", "The housing company repairs the pipes in the building.")],
        embedder,
    )


def test_finnish_keyword_search_matches_other_inflected_forms(knowledge_db: Connection) -> None:
    fill(knowledge_db, FakeEmbedder())

    # The question says "jäännösveroa" and "eräpäivä"; the page says "Jäännösveron" and
    # "eräpäivät". Finnish stemming reduces both to the same stems.
    hits = keyword_search(knowledge_db, "Mikä on jäännösveroa koskeva eräpäivä?", limit=5)

    assert hits[0].url == FINNISH_URL
    assert hits[0].heading_path == "Jäännösvero"


def test_english_keyword_search_uses_english_stemming(knowledge_db: Connection) -> None:
    fill(knowledge_db, FakeEmbedder())

    hits = keyword_search(knowledge_db, "Who is repairing pipe damage?", limit=5)

    assert [hit.url for hit in hits] == [ENGLISH_URL]


def test_heading_words_are_searchable(knowledge_db: Connection) -> None:
    fill(knowledge_db, FakeEmbedder())

    hits = keyword_search(knowledge_db, "korko", limit=5)

    assert [hit.heading_path for hit in hits] == ["Jäännösvero > Korko"]


def test_keyword_search_without_matches_is_empty(knowledge_db: Connection) -> None:
    fill(knowledge_db, FakeEmbedder())

    assert keyword_search(knowledge_db, "zebra giraffe", limit=5) == []


def test_vector_search_ranks_by_similarity(knowledge_db: Connection) -> None:
    embedder = FakeEmbedder()
    fill(knowledge_db, embedder)

    # The fake embedder's vectors are word counts, so the query that repeats the English
    # chunk's words is closest to it.
    hits = vector_search(
        knowledge_db,
        embedder,
        "Housing company\nThe housing company repairs the pipes in the building.",
        limit=3,
    )

    assert hits[0].url == ENGLISH_URL
    assert hits[0].score == pytest.approx(1.0)
    assert [hit.score for hit in hits] == sorted((hit.score for hit in hits), reverse=True)


def test_vector_search_ignores_chunks_from_another_model(knowledge_db: Connection) -> None:
    fill(knowledge_db, FakeEmbedder(model_name="old-model"))

    hits = vector_search(knowledge_db, FakeEmbedder(model_name="new-model"), "pipes", limit=5)

    assert hits == []


def test_hybrid_search_returns_chunks_found_by_either_search(knowledge_db: Connection) -> None:
    embedder = FakeEmbedder()
    fill(knowledge_db, embedder)

    hits = hybrid_search(
        knowledge_db, embedder, "jäännösveron eräpäivät", limit=3, candidates_per_search=10
    )

    assert hits[0].chunk.url == FINNISH_URL
    assert hits[0].keyword_rank == 1
    assert hits[0].vector_rank is not None
    assert len(hits) == 3
