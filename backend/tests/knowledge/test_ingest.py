"""Tests for a full ingestion run against Postgres, with a fake web and a fake embedder.

These use the opt-in `knowledge_db` fixture (see conftest.py): they are skipped unless
KIRJE_TEST_DATABASE_URL is set.
"""

from typing import Any

import psycopg

from app.knowledge.fetcher import PoliteFetcher
from app.knowledge.ingest import (
    ChunkingSettings,
    Ingester,
    IngestReport,
    PageOutcome,
    format_report,
)
from app.knowledge.sources import SourceList
from tests.knowledge_fakes import FAKE_USER_AGENT, FakeClock, FakeEmbedder, FakeWeb, page_html

Connection = psycopg.Connection[tuple[Any, ...]]

SITE = "https://guide.example"
TAX_PAGE = f"{SITE}/en/back-tax"
FINNISH_PAGE = f"{SITE}/fi/jaannosvero"
CHUNKING = ChunkingSettings(target_chars=300, overlap_chars=50)


def source_list(*urls_and_languages: tuple[str, str]) -> SourceList:
    return SourceList.model_validate(
        {
            "organisations": {
                "guide": {
                    "name": "Guide Organisation",
                    "terms_url": f"{SITE}/terms",
                    "licence": "CC BY 4.0",
                    "content_selector": "main",
                }
            },
            "pages": [
                {"url": url, "organisation": "guide", "language": language, "topics": ["tax"]}
                for url, language in urls_and_languages
            ],
        }
    )


def fake_web() -> FakeWeb:
    web = FakeWeb()
    web.add_robots(SITE, "User-agent: *\nDisallow:\n")
    web.add_page(
        TAX_PAGE,
        page_html(
            "Back taxes",
            "<p>Back taxes are paid in two instalments.</p>"
            "<h2>Due dates</h2><p>The due dates are shown on your tax decision.</p>",
        ),
    )
    web.add_page(
        FINNISH_PAGE,
        page_html("Jäännösvero", "<p>Jäännösveron eräpäivät näet verotuspäätöksestä.</p>"),
    )
    return web


def run(
    connection: Connection,
    web: FakeWeb,
    sources: SourceList,
    embedder: FakeEmbedder | None = None,
) -> IngestReport:
    clock = FakeClock()
    fetcher = PoliteFetcher(
        web.client(), FAKE_USER_AGENT, min_delay_seconds=0, clock=clock.time, sleep=clock.sleep
    )
    return Ingester(connection, sources, fetcher, embedder or FakeEmbedder(), CHUNKING).run()


def stored_chunks(connection: Connection) -> list[tuple[str, int, str, str, str]]:
    rows = connection.execute(
        "SELECT url, position, heading_path, text, ts_config::text FROM knowledge_chunks "
        "ORDER BY url, position"
    ).fetchall()
    return [(str(r[0]), int(r[1]), str(r[2]), str(r[3]), str(r[4])) for r in rows]


def test_first_run_stores_pages_and_chunks(knowledge_db: Connection) -> None:
    sources = source_list((TAX_PAGE, "en"), (FINNISH_PAGE, "fi"))

    report = run(knowledge_db, fake_web(), sources)

    assert report.outcomes == {TAX_PAGE: PageOutcome.ADDED, FINNISH_PAGE: PageOutcome.ADDED}
    # Ordered by URL: /en/ sorts before /fi/.
    assert stored_chunks(knowledge_db) == [
        (TAX_PAGE, 0, "Back taxes", "Back taxes are paid in two instalments.", "english"),
        (
            TAX_PAGE,
            1,
            "Back taxes > Due dates",
            "The due dates are shown on your tax decision.",
            "english",
        ),
        (
            FINNISH_PAGE,
            0,
            "Jäännösvero",
            "Jäännösveron eräpäivät näet verotuspäätöksestä.",
            "finnish",
        ),
    ]
    assert report.chunk_count == 3


def test_page_metadata_comes_from_the_source_list(knowledge_db: Connection) -> None:
    run(knowledge_db, fake_web(), source_list((TAX_PAGE, "en")))

    row = knowledge_db.execute(
        "SELECT organisation, language, topics, title, embedding_model FROM knowledge_pages"
    ).fetchone()
    assert row == ("Guide Organisation", "en", ["tax"], "Back taxes", "fake-embedding-model")


def test_chunks_are_embedded_with_their_heading_path(knowledge_db: Connection) -> None:
    embedder = FakeEmbedder()

    run(knowledge_db, fake_web(), source_list((TAX_PAGE, "en")), embedder)

    assert embedder.embedded_passages == [
        "Back taxes\nBack taxes are paid in two instalments.",
        "Back taxes > Due dates\nThe due dates are shown on your tax decision.",
    ]


def test_second_run_with_unchanged_pages_embeds_nothing(knowledge_db: Connection) -> None:
    sources = source_list((TAX_PAGE, "en"))
    web = fake_web()
    run(knowledge_db, web, sources)
    first_fetch = knowledge_db.execute("SELECT fetched_at FROM knowledge_pages").fetchone()
    embedder = FakeEmbedder()

    report = run(knowledge_db, web, sources, embedder)

    assert report.outcomes == {TAX_PAGE: PageOutcome.UNCHANGED}
    assert embedder.embedded_passages == []
    second_fetch = knowledge_db.execute("SELECT fetched_at FROM knowledge_pages").fetchone()
    assert first_fetch is not None and second_fetch is not None
    assert second_fetch[0] > first_fetch[0]


def test_changed_page_replaces_its_chunks(knowledge_db: Connection) -> None:
    sources = source_list((TAX_PAGE, "en"))
    web = fake_web()
    run(knowledge_db, web, sources)
    web.add_page(TAX_PAGE, page_html("Back taxes", "<p>New rules apply from 2027.</p>"))

    report = run(knowledge_db, web, sources)

    assert report.outcomes == {TAX_PAGE: PageOutcome.UPDATED}
    assert [chunk[3] for chunk in stored_chunks(knowledge_db)] == ["New rules apply from 2027."]


def test_changing_the_embedding_model_re_embeds_every_page(knowledge_db: Connection) -> None:
    sources = source_list((TAX_PAGE, "en"))
    web = fake_web()
    run(knowledge_db, web, sources)

    report = run(knowledge_db, web, sources, FakeEmbedder(model_name="another-model"))

    assert report.outcomes == {TAX_PAGE: PageOutcome.UPDATED}
    row = knowledge_db.execute("SELECT embedding_model FROM knowledge_pages").fetchone()
    assert row == ("another-model",)


def test_page_removed_from_the_source_list_is_deleted(knowledge_db: Connection) -> None:
    web = fake_web()
    run(knowledge_db, web, source_list((TAX_PAGE, "en"), (FINNISH_PAGE, "fi")))

    report = run(knowledge_db, web, source_list((TAX_PAGE, "en")))

    assert report.removed == [FINNISH_PAGE]
    assert {chunk[0] for chunk in stored_chunks(knowledge_db)} == {TAX_PAGE}


def test_failed_page_keeps_its_stored_version_and_others_continue(
    knowledge_db: Connection,
) -> None:
    sources = source_list((TAX_PAGE, "en"), (FINNISH_PAGE, "fi"))
    web = fake_web()
    run(knowledge_db, web, sources)
    del web.responses[TAX_PAGE]  # the page now answers 404
    web.add_page(FINNISH_PAGE, page_html("Jäännösvero", "<p>Uusi teksti.</p>"))

    report = run(knowledge_db, web, sources)

    assert report.outcomes == {TAX_PAGE: PageOutcome.FAILED, FINNISH_PAGE: PageOutcome.UPDATED}
    assert "answered 404" in report.failures[TAX_PAGE]
    texts = [chunk[3] for chunk in stored_chunks(knowledge_db)]
    assert "Back taxes are paid in two instalments." in texts
    assert "Uusi teksti." in texts


def test_chunks_over_the_token_limit_are_counted(knowledge_db: Connection) -> None:
    # The fake counts words as tokens: "Back taxes > Due dates\nThe due dates are shown on
    # your tax decision." is 14 of them (the ">" counts as one).
    embedder = FakeEmbedder(max_tokens=10)

    report = run(knowledge_db, fake_web(), source_list((TAX_PAGE, "en")), embedder)

    assert report.truncated_chunks == 1
    assert report.longest_chunk_tokens == 14


def test_report_summary_lists_failures() -> None:
    report = IngestReport(
        outcomes={TAX_PAGE: PageOutcome.FAILED, FINNISH_PAGE: PageOutcome.ADDED},
        failures={TAX_PAGE: "answered 404"},
        chunk_count=4,
    )

    summary = format_report(report, max_tokens=512)

    assert "1 added, 0 updated, 0 unchanged, 1 failed, 0 removed" in summary
    assert f"FAILED {TAX_PAGE}: answered 404" in summary
