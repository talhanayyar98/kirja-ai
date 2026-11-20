# Kirje

Kirje (Finnish for "letter") will help people living in Finland understand official
letters from agencies such as Vero, Kela, Migri and Traficom. You upload a photo or PDF
of a letter and get a plain-language explanation, the deadlines, amounts and required
actions (each linked to the sentence it came from), and a chat that answers only from
the letter and public agency guidance, with citations.

> **Status: Phase 1 (document intake and OCR).** The backend turns an uploaded PDF, PNG
> or JPEG into text, with an OCR confidence score and warnings. There is no redaction,
> LLM analysis or upload page yet. The build plan is in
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
cp .env.example .env        # then set POSTGRES_PASSWORD (letters, digits, - and _ only)
docker compose up --build   # same as: make dev
```

- Frontend: http://localhost:3000 shows the backend and database status.
- Backend: http://localhost:8000/health returns `{"status": "ok", "db": "ok"}`.

All three services listen on 127.0.0.1 only.

### Try the text extraction

```sh
curl -F "file=@backend/eval/fixtures/letters/vero_payment_reminder_photo.jpg" \
  http://localhost:8000/letters/analyze
```

The response has the text of each page, whether it came from the PDF's text layer or
from OCR, the mean OCR confidence (0-100), and warnings such as `low_ocr_confidence`.
HEIC photos are not supported (see ADR-010); export them as JPEG first.

The files in `backend/eval/fixtures/letters/` are **fictional** test letters with
invented people and numbers. They are rendered from the `.txt` files by
`uv run python -m eval.fixtures.generate_letters` (run in `backend/`).

## Develop without Docker

Needs [uv](https://docs.astral.sh/uv/), Node.js 24, and Tesseract with Finnish language
data (on macOS: `brew install tesseract tesseract-lang`). The database still runs in
Docker (`docker compose up db`).

```sh
# Backend
cd backend
cp .env.example .env        # use the same database password as the root .env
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
| `make test`      | Run the backend tests (pytest; needs Tesseract with Finnish data)  |
| `make lint`      | ruff, ruff format check and mypy; ESLint, Prettier check and `tsc` |
| `make format`    | Auto-format both apps                                              |
| `make gen-types` | Regenerate the frontend's API types from the backend's OpenAPI schema |
| `make ingest`    | Fill the knowledge base (Phase 4, not built yet)                   |
| `make eval`      | Run the evaluation harness (Phase 8, not built yet)                |

## Repository layout

```text
backend/    FastAPI app (app/), tests (tests/), evaluation harness (eval/)
frontend/   Next.js app (src/app, src/components, src/lib)
docs/       Spec, architecture decisions, privacy notes
```

Modules that later phases will build already exist as files that contain only a
docstring saying what they are for and which phase builds them.
