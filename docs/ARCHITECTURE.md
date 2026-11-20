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

### ADR-007: The upload size limit is enforced before the body is parsed

- **Context:** FastAPI parses a multipart upload completely before the endpoint runs, and
  Starlette writes file parts to a temporary file with no size cap (checked in the
  installed Starlette 1.10 source: `max_part_size` applies only to plain form fields). A
  size check inside the endpoint would run after a huge upload had been buffered.
- **Decision:** `BodySizeLimitMiddleware` rejects POST/PUT/PATCH requests whose
  `Content-Length` exceeds `MAX_UPLOAD_BYTES` plus 64 KiB of multipart framing (413),
  and chunked bodies without a length (411). The endpoint checks the file size again
  exactly. CORS wraps this middleware, so the browser can read the 413.
- **Verified:** with uvicorn 0.54, a request declaring `Content-Length: 10` but sending
  100,000 bytes delivered exactly 10 bytes to the app; the rest was rejected as a
  malformed next request.
- **Consequences:** clients must send `Content-Length`, which browsers do for form uploads.

### ADR-008: PDF text layer or OCR is decided per page

- **Context:** a letter PDF can be digitally created (exact text layer), scanned (image
  only, often with an empty or junk text layer), or a mix.
- **Decision:** each page's text layer is used if it has at least 40 letters; otherwise
  the page is rendered at 300 DPI (capped at 4200 px on its longer side) and OCR'd.
- **Consequences:** exact text wherever it exists, OCR only where needed. A page of
  real but very short text (under 40 letters) is OCR'd, which gives the same text
  more slowly.

### ADR-009: OCR confidence threshold of 85, calibrated on the fixtures

- **Context:** the user must be warned when the text may be unreliable. Tesseract
  reports a 0-100 confidence per word.
- **Decision:** warn for every OCR page whose mean word confidence is below
  `OCR_LOW_CONFIDENCE_THRESHOLD` (default 85). Measured on the two fictional fixture
  letters (Tesseract 5.5.4 locally / 5.5.0 in Docker):

  | Variant | Mean confidence |
  | ------- | --------------- |
  | Clean 300 DPI scan (PNG, scanned PDF) | 92.0-95.0 |
  | Phone photo, tilted 3 degrees | 93.5-94.9 |
  | Degraded photo variants tried during tuning | 62-81 |
  | Committed low-quality fixture | 62.4-68.0 |

  85 sits between the two groups.
- **Consequences / limits:** confidence is a proxy, not a correctness measure. A page
  scored 92.0 and still read "viimeistään" as "viimeistaan"; a degraded page scored
  79.2 and read all checked key words correctly. The threshold was calibrated on two
  synthetic letters only; Phase 8's larger fixture set should re-check it.

### ADR-010: HEIC photos are not supported

- **Context:** iPhones save photos as HEIC. Pillow 13 cannot read HEIC; the usual plugin,
  pillow-heif, is BSD-licensed as source, but its binary wheels are GPLv2 because they
  bundle the x265 library (stated in the wheel's `LICENSES_bundled.txt`).
- **Decision:** no HEIC support. HEIC/HEIF files are recognised by their bytes and
  rejected with "export the photo as JPEG or PNG", rather than a generic error.
- **Consequences:** iPhone users may need one extra step.

### ADR-011: Temporary files are deleted in `finally`, and live in RAM in Docker

- **Context:** two libraries write letter data to temporary files: Starlette spools
  uploads over 1 MB to an anonymous temporary file, and pytesseract saves each page image
  to `/tmp/tess_*` for the tesseract process (checked in pytesseract 0.3.13).
- **Decision:** rely on the libraries' cleanup, and mount `/tmp` as a 256 MB tmpfs in
  the backend container. Starlette's spooled file is a Python `tempfile.TemporaryFile`,
  which on Linux and macOS never has a visible name (created with `O_TMPFILE`, or
  unlinked straight after opening; checked in the CPython 3.13 source), and FastAPI
  closes it after the response. pytesseract deletes its files in a `finally` block.
- **Verified:** a test points the temp directory at an empty folder, forces the upload
  onto disk, records pytesseract's temp files, and asserts the folder is empty after the
  request. After uploading every fixture to the Docker container, its `/tmp` was empty.
- **Consequences:** even a crash between writing and deleting leaves nothing on disk in
  Docker. Outside Docker (`uvicorn` run locally), `/tmp` is the host's normal disk.

### ADR-012: Deskew by projection profile with row-to-row differences

- **Context:** photos of letters are often tilted a few degrees, which hurts OCR.
- **Decision:** on a 1000 px wide copy, try rotations from -10 to +10 degrees in 0.5
  degree steps and keep the one where the per-row ink sums change most sharply (sum of
  squared differences between neighbouring rows). Rotations under 0.5 degrees are skipped.
- **Why differences, not variance:** the first version scored angles by the variance of
  the row sums. On the noisy low-quality photo it estimated 0 degrees for a 6 degree tilt,
  because the dark background around the rotated page dominated the variance. With
  differences it found -6.0, and that photo's OCR confidence rose from about 58 to 80.
- **Consequences:** 90 and 180 degree rotations are not detected (EXIF orientation from
  phones is applied, which covers the common case).
