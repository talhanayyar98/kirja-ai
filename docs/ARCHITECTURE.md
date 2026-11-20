# Architecture

## Overview

```mermaid
flowchart LR
    browser["Browser<br/>Next.js (App Router, TypeScript)"] -- "HTTP/JSON<br/>typed by generated OpenAPI types" --> api["FastAPI backend"]
    api -- "plain SQL (psycopg)" --> db[("PostgreSQL 18 + pgvector 0.8.7")]
```

The processing pipeline (intake → OCR → redact → extract → ground-check, and retrieve →
answer → cite) is added phase by phase; see [PROJECT_SPEC.md](PROJECT_SPEC.md).

## Decisions

Each entry is short on purpose: the context, the decision, and what it costs.

### ADR-001: Two apps and one database, orchestrated in plain Python

- **Context:** The pipeline is a fixed sequence of steps, not open-ended agent behaviour.
- **Decision:** One Next.js frontend, one FastAPI backend, one Postgres database. The
  backend calls each step from ordinary Python functions; no agent framework, no extra
  services.
- **Consequences:** Every step can be read, tested and explained on its own. Anything a
  framework would provide (retries, tracing) is written by hand where it is needed.

### ADR-002: Plain SQL through psycopg, with a small migration runner

- **Context:** The spec asks for plain-SQL, numbered migration files, and the schema is
  small (a chunks table, later).
- **Decision:** No ORM. Queries are SQL strings run with psycopg 3. `app/db/migrate.py`
  applies `app/db/migrations/NNNN_name.sql` files in order, each in its own transaction,
  and records them in `schema_migrations`. The backend container runs it before starting.
- **Consequences:** Every query is visible. There are no down-migrations, and no lock
  against two processes migrating at once (fine for one backend container).

### ADR-003: Frontend types are generated from the backend's OpenAPI schema

- **Context:** The frontend and backend must agree on every request and response shape.
- **Decision:** `make gen-types` exports FastAPI's OpenAPI schema (without starting a
  server) and runs openapi-typescript to write `frontend/src/lib/api-types.ts`. Only
  `lib/api-client.ts` calls the backend, and it uses those types.
- **Consequences:** A backend contract change shows up as a TypeScript error after
  regenerating. Responses are not re-validated at runtime in the browser; the backend
  already validates them against the same Pydantic models.

### ADR-004: `/health` always answers HTTP 200, with the state in the body

- **Context:** The home page should show *which* part is down, not just that something is.
- **Decision:** `GET /health` returns `{"status": "ok" | "degraded", "db": "ok" | "error"}`
  with HTTP 200. A database failure is logged with its reason.
- **Consequences:** A load balancer readiness probe could not use the status code alone;
  revisit when deploying (Phase 9).

### ADR-005: Configuration only from environment variables, through one class

- **Context:** The spec requires env-only configuration and loud failures.
- **Decision:** `app/config.py` holds a single Pydantic Settings class. Values that have
  no safe default (`DATABASE_URL`, `CORS_ORIGINS`) are required, so a missing one stops
  the app at startup. Compose uses `${VAR:?message}` for the same reason. Settings are
  added only when code uses them.
- **Consequences:** Running anything locally needs an env file (`backend/.env`), copied
  from `backend/.env.example`.

### ADR-006: Toolchain versions

- **Python 3.13:** before choosing it, every planned heavy dependency (spaCy, PyTorch,
  sentence-transformers, pypdfium2) was resolved for Linux arm64 and x86-64 using
  pre-built wheels only.
- **Exact pins:** Python dependencies are pinned with `uv add --bounds exact` and locked
  in `uv.lock`; npm dependencies are pinned exactly in `package.json` and locked in
  `package-lock.json`.
- **ESLint 9, not 10:** `eslint-config-next` 16.4.6 bundles `eslint-plugin-react`,
  `eslint-plugin-jsx-a11y` and `eslint-plugin-import`, whose peer dependencies stop at
  ESLint 9. ESLint 10 ran, but as an unsupported combination. Revisit when
  `eslint-config-next` supports ESLint 10.
- **Next.js config:** the scaffold's `cacheComponents` and `partialPrefetching` flags
  were removed. They control server-side caching of data, the frontend fetches nothing
  on the server, and nothing derived from a letter should be cached server-side.
