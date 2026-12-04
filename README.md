# Kirje

Kirje (Finnish for "letter") will help people living in Finland understand official
letters from agencies such as Vero, Kela, Migri and Traficom. You upload a photo or PDF
of a letter and get a plain-language explanation, the deadlines, amounts and required
actions (each linked to the sentence it came from), and a chat that answers only from
the letter and public agency guidance, with citations.

> **Status: Phase 8 (evaluation).** The backend turns an uploaded PDF, PNG
> or JPEG into text, replaces personal data with placeholders, and has an LLM extract the
> deadlines, amounts, reference numbers and required actions from the redacted text.
> Every item is then checked against the letter: its quote must be found in the text, and
> dates and amounts are read from the letter itself. Items that cannot be confirmed are
> listed as uncertainties, not facts. A knowledge base of 84 public guidance pages of
> InfoFinland, Vero, Kela, Migri and Traficom (Finnish and English) is searched by
> meaning and by keyword, and `POST /chat` answers questions about the letter from the
> letter and those pages, citing a letter line or a page after every claim, or refuses.
> `POST /actions/ics` turns the verified deadlines into a calendar file with reminders,
> and `POST /actions/reply-draft` drafts a reply or next-step checklist in Finnish and the
> user's language, checked so that it holds no number the letter does not.
> The web app has an upload page and a results page: summary, deadlines, actions and amounts
> (each linked to its place in the letter), the calendar file, the reply draft and the chat.
> No answer from the real LLM has been checked yet: that needs a working API key. For the
> same reason the evaluation has only measured the parts that need no LLM. The build plan is in
> [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md); nothing below claims more than what runs.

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

- Frontend: http://localhost:3000 is the upload page; it also shows the backend and
  database status.
- Backend: http://localhost:8000/health returns `{"status": "ok", "db": "ok"}`.

All three services listen on 127.0.0.1 only.

### Try it

Open http://localhost:3000 and upload one of the fictional letters in
`backend/eval/fixtures/letters/`, or call the API directly:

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

The chat answers from public guidance pages. They are listed, with the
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

### Asking about a letter

`POST /chat` takes JSON: the `redacted_text` and `analysis` exactly as
`/letters/analyze` returned them, the conversation so far and the question.

```sh
curl -H "Content-Type: application/json" http://localhost:8000/chat -d '{
  "letter": {"redacted_text": "Verohallinto\nMaksa summa viimeistään 15.3.2027.", "analysis": null},
  "history": [],
  "question": "When do I have to pay?",
  "output_language": "en"
}'
```

The response has the `answer` with markers such as `[L2]` (line 2 of the letter, counting
non-empty lines) and `[1]` (a guidance passage), the `citations` they point to (the
letter line, or the page's URL, section, excerpt and licence), `refused` with a
`refusal_reason`, and the placeholder mapping for any personal data in the question.
The backend refuses, with its own message naming the letter's sender, when no source
supports an answer: a guidance passage is only used if it is similar enough to the
question (a threshold calibrated on questions), the model must say whether the sources
answer, and every citation must point at a source it was given, or the answer is
regenerated once and then refused. How and why: ADR-029 to ADR-032 in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The backend now loads the embedding model
at startup, so it needs the knowledge base ingested and about 1 GB more memory.

### Calendar file and reply draft

Both take the `analysis` exactly as `/letters/analyze` returned it.

```sh
# The verified deadlines as a .ics file: one all-day event each, with a reminder at
# 09:00 three days before (ICS_REMINDER_DAYS_BEFORE).
curl -H "Content-Type: application/json" http://localhost:8000/actions/ics \
  -d '{"analysis": <analysis>}' -o kirje-deadlines.ics

# A reply or next-step checklist in Finnish, plus a translation unless the language is fi.
curl -H "Content-Type: application/json" http://localhost:8000/actions/reply-draft \
  -d '{"letter": {"redacted_text": "<redacted_text>", "analysis": <analysis>}, "output_language": "en"}'
```

The calendar is built in memory and nothing in it is sent anywhere; a letter with no
confirmed deadline returns 422. The draft is written by the LLM from the analysis only
(redacted again first). It comes with `kind` (`reply` or `checklist`), the Finnish text,
the translation and a `review_notice` that the UI must show. If the draft contains a
number or placeholder that is not in the analysis, it is regenerated once, then refused
with 502. How and why: ADR-033 and ADR-034 in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

The files in `backend/eval/fixtures/letters/` are **fictional** test letters with
invented people and numbers. They are rendered from the `.txt` files by
`uv run python -m eval.fixtures.generate_letters` (run in `backend/`). Each letter has a
`.gold.json` file listing the personal data redaction must remove, the values it
must keep, and what the analysis should extract. Measurement and check scripts, run in `backend/`:

| Command | What it does |
| ------- | ------------ |
| `uv run python -m eval.measure_name_detection` | Name-detection coverage (PRIVACY.md) |
| `uv run python -m eval.measure_grounding_threshold` | Similarity of true and false quotes, for the grounding threshold (ADR-019) |
| `uv run python -m eval.measure_relevance_threshold` | Similarity of calibration questions to the knowledge base and to letters, for the chat's relevance threshold (ADR-030; needs the ingested database) |
| `uv run python -m eval.chat_demo` | Five questions about a fictional letter with the **real** LLM (six paid calls) |
| `uv run python -m eval.actions_demo <dir>` | Calendar files (into `<dir>`) and reply drafts for every fixture with the **real** LLM (at least eight paid calls) |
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
# The backend loads the embedding model at startup; this keeps Hugging Face's telemetry off.
HF_HUB_DISABLE_TELEMETRY=1 uv run uvicorn app.main:create_app --factory --reload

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
| `make test`      | Run the backend tests (pytest; needs Tesseract with Finnish data; the LLM, the embedding model and the web are faked) and the frontend tests (Node's test runner) |
| `make lint`      | ruff, ruff format check and mypy; ESLint, Prettier check and `tsc` |
| `make format`    | Auto-format both apps                                              |
| `make gen-types` | Regenerate the frontend's API types from the backend's OpenAPI schema |
| `make ingest`    | Fetch the pages in `sources.yaml` and fill the knowledge base      |
| `make eval`      | Evaluate the app on the fictional letters and write a report to `backend/eval/reports/` (about 100 paid LLM calls; `make eval ARGS=--skip-llm` makes none) |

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
