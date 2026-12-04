# Development

How to work on the code. To only run the app, the [README](../README.md) is enough.

## Run it without Docker

You need [uv](https://docs.astral.sh/uv/), Node.js 24, and Tesseract with Finnish language data
(on macOS: `brew install tesseract tesseract-lang`). The database still runs in Docker.

```sh
docker compose up db        # needs the root .env

# Backend, in another terminal
cd backend
cp .env.example .env        # same database password as the root .env; set ANTHROPIC_API_KEY,
                            # LLM_MODEL and EMBEDDING_MODEL
uv sync
HF_HUB_DISABLE_TELEMETRY=1 uv run uvicorn app.main:create_app --factory --reload

# Frontend, in a third terminal
cd frontend
cp .env.example .env.local
npm ci
npx next telemetry disable  # Next.js sends anonymous usage data unless disabled
npm run dev
```

The backend loads the embedding model when it starts (about 1 GB, downloaded the first time).

## Commands

| Command          | What it does                                                       |
| ---------------- | ------------------------------------------------------------------ |
| `make dev`       | Build and start db, backend and frontend with Docker Compose       |
| `make test`      | Run the backend and frontend tests. The LLM, the embedding model and the web are faked; Tesseract is not |
| `make lint`      | ruff, ruff format check and mypy; ESLint, Prettier check and `tsc` |
| `make format`    | Auto-format both apps                                              |
| `make gen-types` | Regenerate the frontend's API types from the backend's OpenAPI schema |
| `make ingest`    | Fetch the pages in `sources.yaml` and fill the knowledge base      |
| `make eval`      | Evaluate the app and write a report to `backend/eval/reports/` (about 100 paid LLM calls; `make eval ARGS=--skip-llm` makes none) |

The SQL tests need Postgres, and are skipped unless `KIRJE_TEST_DATABASE_URL` is set. Each test
works in its own temporary schema, so the compose database is safe to use (ADR-028):

```sh
cd backend
KIRJE_TEST_DATABASE_URL=postgresql://kirje:<password>@localhost:5432/kirje uv run pytest
```

## The API

http://localhost:8000/docs describes every endpoint and field. To analyse a letter from the
command line:

```sh
curl -F "file=@backend/eval/fixtures/letters/vero_payment_reminder.png" \
  -F "output_language=en" http://localhost:8000/letters/analyze
```

`POST /chat`, `/actions/ics` and `/actions/reply-draft` take the `analysis` (and, except for
the calendar file, the `redacted_text`) exactly as that request returned them. The backend
keeps nothing between requests.

| Status | When |
| ------ | ---- |
| 413 | The upload is too large (`MAX_UPLOAD_BYTES`) |
| 415 | The upload is not a PDF, PNG or JPEG |
| 422 | The request or file is not usable (unreadable, too many pages, too slow to read), or the letter has no confirmed deadline to put in a calendar |
| 429 | More than `RATE_LIMIT_PER_MINUTE` letters, questions and drafts from one address |
| 502 | The LLM failed, or its draft did not pass the checks |
| 503 | The chat could not reach the guidance database |

Each has a readable `detail`, which the web app shows. Every response has an `X-Request-ID`
header; the same ID is on every log line of that request.

## The knowledge base

The pages are listed in [sources.yaml](../backend/app/knowledge/sources.yaml), with the review of
each site's robots.txt and terms of use (ADR-023). `make ingest` waits at least 5 seconds between
requests to one site and obeys robots.txt. Put your contact details in `INGEST_USER_AGENT`
first. Running it again only embeds pages that changed, and deletes pages removed from
`sources.yaml`. A page that fails keeps its old version, and the command exits with status 1.

To see what a question finds:

```sh
cd backend && uv run python -m app.retrieval.debug "Milloin jäännösvero pitää maksaa?"
```

## Test letters and measurements

The letters in `backend/eval/fixtures/letters/` are **fictional**, with invented people and
numbers. They are rendered from the `.txt` files by `uv run python -m
eval.fixtures.generate_letters`. Each has a `.gold.json` file with the personal data that
redaction must remove, the values it must keep, and what the analysis should find.

These scripts, run in `backend/` with `uv run python -m`, produced the numbers in
[ARCHITECTURE.md](ARCHITECTURE.md) and [PRIVACY.md](PRIVACY.md):

| Script | What it measures |
| ------ | ---------------- |
| `eval.measure_name_detection` | How many names redaction finds |
| `eval.measure_grounding_threshold` | How similar true and false quotes are to the letter (ADR-019) |
| `eval.measure_relevance_threshold` | How similar questions are to the guidance and to letters (ADR-030) |

These call the **real** LLM, and cost money:

| Script | What it shows |
| ------ | ------------- |
| `eval.analyze_fixtures [--variant png]` | The analysis of every letter (one call each) |
| `eval.chat_demo` | Five questions about one letter (six calls) |
| `eval.actions_demo <dir>` | Calendar files, written to `<dir>`, and reply drafts (at least eight calls) |

## Repository layout

```text
backend/    FastAPI app (app/), tests (tests/), evaluation (eval/)
frontend/   Next.js app (src/app, src/components, src/lib)
docs/       Spec, architecture decisions, privacy, development and deployment notes
```
