-- The knowledge base: public guidance pages and the chunks they are split into.
--
-- Two tables, so that what belongs to a page (where it came from, when it was fetched,
-- the hash that makes re-ingestion idempotent) is stored once, and a page's chunks can be
-- replaced together when the page changes. See ADR-023 to ADR-027 in docs/ARCHITECTURE.md.

CREATE TABLE knowledge_pages (
    url text PRIMARY KEY,
    organisation text NOT NULL,
    -- ISO 639-1 code from sources.yaml ('fi' or 'en'); decides the text-search config.
    language text NOT NULL,
    topics text[] NOT NULL,
    title text NOT NULL,
    -- SHA-256 of everything that shapes the stored chunks (cleaned text, chunk settings,
    -- embedding model and prefixes). Unchanged hash: the page is skipped on re-ingestion.
    content_hash text NOT NULL,
    -- Chunks embedded with one model must never be compared with a query embedded by
    -- another, so searches filter on this.
    embedding_model text NOT NULL,
    -- When the page was last fetched successfully, changed or not. Kela's and InfoFinland's
    -- terms both expect reused content to be kept current, so this is shown with citations.
    fetched_at timestamptz NOT NULL
);

CREATE TABLE knowledge_chunks (
    chunk_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    url text NOT NULL REFERENCES knowledge_pages (url) ON DELETE CASCADE,
    -- Order of the chunk within its page, from 0.
    position integer NOT NULL,
    -- The page title and the headings above the chunk, joined with ' > ', for example
    -- 'Tax card > Tax number'. Plain text rather than text[] so the generated column below
    -- can use it: array_to_string() is not immutable, and generated columns must be.
    heading_path text NOT NULL,
    text text NOT NULL,
    -- Postgres text-search config for the page's language ('finnish' or 'english').
    -- Stored per chunk so a query can be parsed with the same rules as the chunk it is
    -- matched against (see retrieval/keyword_search.py).
    ts_config regconfig NOT NULL,
    -- No fixed dimension, so changing EMBEDDING_MODEL needs no migration. The price is
    -- that pgvector cannot build an approximate index on it; at a few thousand chunks an
    -- exact scan takes milliseconds, so none is needed (ADR-026).
    embedding vector NOT NULL,
    -- The heading path weighs more (A) than body text (B) in ranking. Generated, so it can
    -- never disagree with the text it was built from.
    tsv tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector(ts_config, heading_path), 'A')
        || setweight(to_tsvector(ts_config, text), 'B')
    ) STORED,
    UNIQUE (url, position)
);

CREATE INDEX knowledge_chunks_tsv_idx ON knowledge_chunks USING gin (tsv);
