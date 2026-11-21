# Kirje

Kirje (Finnish for "letter") will help people living in Finland understand official
letters from agencies such as Vero, Kela, Migri and Traficom. You upload a photo or PDF
of a letter and get a plain-language explanation, the deadlines, amounts and required
actions (each linked to the sentence it came from), and a chat that answers only from
the letter and public agency guidance, with citations.

> **Status: Phase 4 (knowledge base ingestion).** The backend turns an uploaded PDF, PNG
> or JPEG into text, replaces personal data with placeholders, and has an LLM extract the
> deadlines, amounts, reference numbers and required actions from the redacted text.
> Every item is then checked against the letter: its quote must be found in the text, and
> dates and amounts are read from the letter itself. Items that cannot be confirmed are
> listed as uncertainties, not facts. A separate command builds a knowledge base from 84
> public guidance pages of InfoFinland, Vero, Kela, Migri and Traficom (Finnish and
> English) and searches it by meaning, by keyword, and both combined. There is no chat or upload page yet. The build
> plan is in [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md); nothing below claims more than
> what runs.

Not legal or financial advice. Always check with the agency.

## Architecture

```mermaid
flowchart LR
    browser["Browser<br/>Next.js frontend"] -- "HTTP/JSON" --> api["FastAPI backend"]
    api --> db[("PostgreSQL + pgvector")]
```

Design decisions are recorded in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), and what
happens to data in [docs/PRIVACY.md](docs/PRIVACY.md).

## Run it with Docker

Needs Docker with Compose v2.

```sh
cp .env.example .env        # then set POSTGRES_PASSWORD (letters, digits, - and _ only),
                            # ANTHROPIC_API_KEY, LLM_MODEL and EMBEDDING_MODEL
docker compose up --build   # same as: make dev
```

- Frontend: http://localhost:3000 shows the backend and database status.
- Backend: http://localhost:8000/health returns `{"status": "ok", "db": "ok"}`.

All three services listen on 127.0.0.1 only.

### Try it

```sh
curl -F "file=@backend/eval/fixtures/letters/vero_payment_reminder.png" \
  -F "output_language=en" \
  http://localhost:8000/letters/analyze
```

`output_language` is one of `en`, `fi`, `sv`, `uk`, `ru`, `et`, `ar` (default `en`). The
response has:

- `analysis`: the sender, letter type, a plain-language summary, and the deadlines,
  amounts, reference numbers and required actions. Each has a `source` quote taken from
  the letter, and `uncertainties` lists what could not be determined or confirmed. Null
  when no text was found.
- the redacted text (personal data replaced by placeholders such as `[HETU_1]` and
  `[NAME_2]`), the same per page with each page's source (PDF text layer or OCR), the mean
  OCR confidence (0-100) and warnings such as `low_ocr_confidence`;
- the placeholder-to-original mapping that the browser will use to show the real values.

A failure of the LLM step returns 502 with a readable `detail`. How grounding works and
how its threshold was chosen: ADR-018 to ADR-021 in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). What is sent to the LLM provider and how
long it keeps it: [docs/PRIVACY.md](docs/PRIVACY.md).
What is and is not redacted, and how well name detection works, is in
[docs/PRIVACY.md](docs/PRIVACY.md). HEIC photos are not supported (ADR-010).

The first Docker build downloads spaCy's Finnish model (231 MB). It is licensed
CC BY-SA 4.0; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### The knowledge base

The chat (Phase 5) will answer from public guidance pages. They are listed, with the
review of each site's robots.txt and terms of use, in
[backend/app/knowledge/sources.yaml](backend/app/knowledge/sources.yaml): 22 InfoFinland
pages (CC BY 4.0), 12 vero.fi pages (free reuse), 24 kela.fi pages (free use with
attribution), 12 migri.fi pages and 14 traficom.fi pages.

**Migri and Traficom have not given permission yet.** Migri's terms reserve all rights
and Traficom publishes no terms for its text. They are included so the app can be built
and tested on the letters it is for, and permission is being asked. Until it is granted,
use the knowledge base for local development only; ADR-023 has the details.

```sh
docker compose up db        # the database must be running
make ingest                 # fetch, clean, chunk, embed and store (84 pages, 5 s apart per site)
cd backend && uv run python -m app.retrieval.debug "Milloin jäännösvero pitää maksaa?"
```

`make ingest` waits at least 5 seconds between requests to one site, obeys robots.txt,
and sends `INGEST_USER_AGENT` (add your contact details to it in `backend/.env`). The
first run downloads the embedding model (about 1 GB). Running it again re-embeds only
pages whose content changed, and deletes pages removed from `sources.yaml`; a page that
fails keeps its old version, and the command exits with status 1. The debug command
prints the top vector, keyword and hybrid results side by side. How cleaning, chunking,
embedding and search work: ADR-023 to ADR-027 in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

The files in `backend/eval/fixtures/letters/` are **fictional** test letters with
invented people and numbers. They are rendered from the `.txt` files by
`uv run python -m eval.fixtures.generate_letters` (run in `backend/`). Each letter has a
`.gold.json` file listing the personal data redaction must remove and the values it
must keep. Measurement and check scripts, run in `backend/`:

| Command | What it does |
| ------- | ------------ |
| `uv run python -m eval.measure_name_detection` | Name-detection coverage (PRIVACY.md) |
| `uv run python -m eval.measure_grounding_threshold` | Similarity of true and false quotes, for the grounding threshold (ADR-019) |
| `uv run python -m eval.analyze_fixtures [--variant png]` | Full analysis of every fixture with the **real** LLM (needs the key; one paid call per letter) |

## Develop without Docker

Needs [uv](https://docs.astral.sh/uv/), Node.js 24, and Tesseract with Finnish language
data (on macOS: `brew install tesseract tesseract-lang`). The database still runs in
Docker (`docker compose up db`).

```sh
# Backend
cd backend
cp .env.example .env        # same database password as the root .env; set ANTHROPIC_API_KEY,
                            # LLM_MODEL and EMBEDDING_MODEL (tests never read this file)
uv sync
uv run uvicorn app.main:create_app --factory --reload

# Frontend (in another terminal)
cd frontend
cp .env.example .env.local
npm ci
npx next telemetry disable  # Next.js sends anonymous usage data unless disabled
npm run dev
```

## Commands

| Command          | What it does                                                       |
| ---------------- | ------------------------------------------------------------------ |
| `make dev`       | Build and start db, backend and frontend with Docker Compose       |
| `make test`      | Run the backend tests (pytest; needs Tesseract with Finnish data). The LLM, the embedding model and the web are faked |
| `make lint`      | ruff, ruff format check and mypy; ESLint, Prettier check and `tsc` |
| `make format`    | Auto-format both apps                                              |
| `make gen-types` | Regenerate the frontend's API types from the backend's OpenAPI schema |
| `make ingest`    | Fetch the pages in `sources.yaml` and fill the knowledge base      |
| `make eval`      | Run the evaluation harness (Phase 8, not built yet)                |

The SQL tests (full-text search, pgvector, ingestion) need Postgres and are skipped
unless `KIRJE_TEST_DATABASE_URL` is set. Each test works in its own temporary schema, so
the compose database is safe to use (ADR-028):

```sh
cd backend
KIRJE_TEST_DATABASE_URL=postgresql://kirje:<password>@localhost:5432/kirje uv run pytest
```

## Repository layout

```text
backend/    FastAPI app (app/), tests (tests/), evaluation harness (eval/)
frontend/   Next.js app (src/app, src/components, src/lib)
docs/       Spec, architecture decisions, privacy notes
```

Modules that later phases will build already exist as files that contain only a
docstring saying what they are for and which phase builds them.
