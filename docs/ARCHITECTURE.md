# Architecture

## Overview

```mermaid
flowchart LR
    browser["Browser<br/>Next.js (App Router, TypeScript)"] -- "HTTP/JSON<br/>typed by generated OpenAPI types" --> api["FastAPI backend"]
    api -- "plain SQL (psycopg)" --> db[("PostgreSQL 18 + pgvector 0.8.7")]
```

### Analysing a letter (POST /letters/analyze)

```mermaid
flowchart TD
    upload["Upload: PDF, PNG or JPEG"] --> intake["Intake<br/>PDF text layer, or local Tesseract OCR"]
    intake --> redact["Redaction<br/>personal data → [HETU_1], [NAME_1], ..."]
    redact -- "redacted text only" --> extract["Extraction<br/>LLM, structured output (LetterExtraction)"]
    extract --> ground["Grounding<br/>each quote found in the letter;<br/>dates and amounts read from the letter"]
    ground --> response["Response: redacted text, mapping,<br/>LetterAnalysis (verified items + uncertainties)"]
    redact -. "mapping: browser only" .-> response
```

`app/pipeline.py` is the only code that orders these steps. The chat (retrieve → answer →
cite) is added in later phases; see [PROJECT_SPEC.md](PROJECT_SPEC.md).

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

### ADR-013: Redact before anything leaves the server, with typed placeholders

- **Context:** letters contain identity codes, account numbers, names and addresses.
  From Phase 3 their text goes to an external LLM.
- **Decision:** `app/pipeline.py` runs intake and then redaction, and is the only place
  that orders the steps, so no later step can see unredacted text. Personal data becomes
  typed, numbered placeholders (`[HETU_1]`, `[NAME_2]`); the same value gets the same
  placeholder on every page. The mapping is returned to the user's browser in the same
  response and is never logged or stored.
- **Why typed placeholders rather than deleting the text:** the LLM can still reason
  about the letter ("pay [IBAN_1] by 15.3.2027", "[NAME_2] is the case handler"), and
  the browser can put the real values back.
- **Consequences:** the redactor is only as good as its detectors (see PRIVACY.md).

### ADR-014: Checksums decide HETU and IBAN detection

- **Context:** HETU- and IBAN-shaped strings also occur as case numbers and payment
  references, which the user needs.
- **Decision:** a candidate is redacted only if it passes its checksum (HETU: real date
  and the mod-31 check character from DVV's published rules; IBAN: mod-97). RF creditor
  references pass mod-97 too, so they are excluded by their "RF" prefix. The HETU
  individual number is not range-checked, so codes outside DVV's "002-899 in practice"
  range (which the fixtures use) are still redacted.
- **Consequences:** an identifier damaged by OCR fails its checksum and stays visible.
  This is a deliberate trade-off against redacting reference numbers by mistake; it is
  listed as a known gap.

### ADR-015: Detector priority on overlap

- **Context:** detectors can claim overlapping text: "010170-988" inside the HETU
  "010170-988C" looks like a phone number; the name model sometimes tags the name part
  of an email address.
- **Decision:** overlaps are resolved by priority HETU > IBAN > EMAIL > PHONE > ADDRESS >
  NAME, then by length. Checksum-validated and strict patterns are more trustworthy than
  the statistical name model.

### ADR-016: spaCy `fi_core_news_lg` for names, chosen by measurement

- **Context:** the spec names spaCy's Finnish pipeline. It comes in three sizes. Its
  licence is CC BY-SA 4.0 (from its training data); Talha approved using it with
  attribution, given in THIRD_PARTY_NOTICES.md.
- **Decision:** `lg`. On 44 labelled fictional names it fully covered 38, against 37
  for `md`, and missed 1 of 14 non-Finnish names against 4 for `md`. Cost: a 231 MB
  download and about 76 MB more memory than `md`. Only the `tok2vec` and `ner`
  components are loaded. The model is loaded at startup, so a missing model stops the
  server instead of failing the first upload, and calls are serialised with a lock
  because spaCy does not promise thread safety.
- **Consequences:** about 86% of names are fully hidden on the test set; the misses are
  documented in PRIVACY.md.

### ADR-017: Addresses are detected as a two-line block

- **Context:** street names have no closed list of suffixes, so a street pattern alone
  would either miss streets or match ordinary sentences.
- **Decision:** an address is a line ending in a house number (with optional staircase
  and apartment) immediately followed by a line with a 5-digit postal code and a town.
  Blank lines between the two are allowed, because Tesseract split them on the Migri
  fixture scan. The whole block becomes one `[ADDRESS_n]`.
- **Consequences:** addresses written inline in a sentence are not detected. A sender's
  PO box address ("PL 325 / 00052 VERO") is redacted too, which is harmless because the
  browser restores it.

### ADR-018: One provider interface; structured outputs plus Pydantic, with one retry

- **Context:** the extraction must come back as data the code can check, and the spec
  asks for a provider interface, a model ID from the environment, and one retry with the
  error message when validation fails.
- **Decision:** `LlmProvider.complete_structured(prompt, schema)` returns a validated
  Pydantic model. The Anthropic implementation sends the schema in the Messages API's
  `output_config.format` (structured outputs), prepared with the SDK's public
  `anthropic.transform_schema`. Validation and the retry live in the base class, so they
  are the same for any provider: if Pydantic rejects the answer, the model gets its own
  answer back plus the error locations and messages (never the values), and one more
  attempt. A second failure is a 502, not a guess. `LLM_MODEL` and `ANTHROPIC_API_KEY`
  are required settings with no default.
- **Why not `messages.parse()`:** it validates inside the SDK and raises without
  returning the answer (checked in anthropic 2.12.0, `lib/_parse/_response.py`), and the
  retry needs the answer to show it back to the model.
- **Why the retry still matters with structured outputs:** the provider enforces the JSON
  schema, but the SDK moves rules a schema cannot express to the API (number ranges,
  patterns) into the field descriptions. Pydantic enforces them: `currency` must match
  `^[A-Z]{3}$`, `deadline_index` must be at least 0, and a model validator checks that
  every `deadline_index` points at an existing deadline, which links two fields.
- **Separate schemas:** the LLM fills `LetterExtraction` (`schemas/extraction.py`), which
  has no `verified` field. The browser gets `LetterAnalysis` (`schemas/letter.py`), built
  by grounding. The LLM schema is not in the OpenAPI document.
- **Consequences:** the configured model must support structured outputs. The request
  sends no `thinking` or `effort` settings, so it does not depend on what a particular
  model accepts; each model's defaults apply. Errors map to 502 with a message the user
  can read; the log line has the status code and request ID.

### ADR-019: Grounding: the quote locates, the letter supplies the values

- **Context:** the spec requires every `source_quote` to be found in the redacted letter,
  with a small fuzzy tolerance (rapidfuzz) and a documented threshold.
- **Decision:** a quote is looked up after collapsing whitespace. An exact match is tried
  first; otherwise rapidfuzz's `partial_ratio` finds the most similar passage, accepted at
  `GROUNDING_MIN_SIMILARITY` (default 90 of 100). The passage is widened to whole words.
  What the user sees as the quote is that passage of the letter, not the model's copy.
- **The danger fuzzy matching creates:** a quote with one changed digit is still very
  similar. "Maksa summa viimeistään 16.3.2027." scores about 97 against the letter's
  "...15.3.2027.". So no value is ever taken from the model's quote. Dates and amounts are
  read from the letter's passage (ADR-020), and reference numbers are shown as the letter
  writes them.
- **How 90 was chosen** (`uv run python -m eval.measure_grounding_threshold`): the worst
  case for a true quote is a model that silently corrects every OCR error it copies. This
  was simulated by scoring each line (3+ words) of a fixture letter's exact text against
  the OCR text of the same letter. False quotes were simulated with lines from the other
  letters.

  | Text the quote is searched in | Lines | Exact | At or above 90 | Lowest |
  | ----------------------------- | ----- | ----- | -------------- | ------ |
  | Clean scan (PNG) | 31 | 31 | 31 | 100 |
  | Phone photo, tilted | 31 | 31 | 31 | 100 |
  | Scanned PDF | 31 | 29 | 30 | 65.4 (a redaction difference, not OCR; see PRIVACY.md) |
  | Deliberately degraded photo | 31 | 3 | 17 | 37.5 |
  | **False quotes** (other letters' lines, 335 comparisons) | | 0 | 0 | highest 70.6 |

  On clean scans and photos OCR reproduced every line exactly, so the tolerance only
  matters on degraded text. There, scores spread evenly from 37 to 97 with no natural
  gap. 90 sits 19 points above the highest false quote and accepts a one-word correction
  in a sentence ("viimeistaan" → "viimeistään" in a 34-character line scores 94.1). A
  lower threshold would accept more quotes from badly damaged text, exactly where the
  letter's own values are least trustworthy.
- **Consequences / limits:** "verified" means "found in the text we extracted", not
  "correct". If OCR misreads a digit, the misread value is what grounding confirms: on the
  degraded photo, OCR read the reference number "4321 8765 2" as "4221 8765 2". The
  `low_ocr_confidence` warning is the guard for that, and the UI must show it next to the
  analysis. The measurement uses four synthetic letters, so the numbers are indicative
  only; Phase 8 re-checks them on a larger set.

### ADR-020: Dates, amounts and reference numbers are read from the letter

- **Deadlines:** `finnish_dates.py` finds every valid d.m.yyyy date in the passage (one
  space after a dot allowed, impossible dates such as 31.2. rejected) and marks dates
  within three words before or one word after a deadline word (viimeistään, eräpäivä,
  mennessä, määräpäivä, ennen, senast, by, before, due, ...). The deadline's date is the
  model's date if the passage contains it; otherwise the passage's only date, or its only
  date next to a deadline word; otherwise the deadline is unverified. When the letter's
  date replaces the model's, the mismatch is logged as a difference in days. The dates
  themselves are not logged, because a misread "deadline" could be a date of birth,
  which the redactor does not hide.
- **Amounts:** the model's number must be written in its passage (`finnish_numbers.py`
  reads "1 234,50", "1234.50" and no-break-space groupings, skipping dates and
  placeholders). The value returned is the letter's, as a `Decimal`; it is sent to the
  browser as a string, so it is never rounded. The model's value is a JSON number in the
  schema only, so that it cannot answer "412,50 €".
- **Reference numbers:** shown as the letter writes them, extended over adjacent digit
  groups. If the model drops the last group of "1234 5678 9012 3", the shortened number is
  still an exact match, and without the extension the user would be shown a reference
  that is one digit short.
- **Not supported** (these end up under "couldn't confirm", the safe direction): month
  names ("15. maaliskuuta 2027"), two-digit years, dates without a year, relative
  deadlines ("within 14 days"; the prompt asks the model to list these as uncertainties
  instead of calculating a date).

### ADR-021: The analysis sits next to the intake results in the response

- **Context:** the spec's `LetterAnalysis` also lists `ocr_confidence` and
  `redaction_counts`.
- **Decision:** `AnalyzeLetterResponse` keeps `ocr_confidence`, `redaction_counts`,
  `warnings`, `redacted_text` and the mapping at the top level (as in Phase 2) and adds
  `analysis: LetterAnalysis | null`. `LetterAnalysis` holds only what extraction and
  grounding produce.
- **Why deviate from the spec:** those two values come from intake and redaction, not
  from the LLM, and exist even when there is nothing to analyse; one copy avoids two
  sources of truth. `ocr_confidence` must also be nullable (a text-layer PDF has no OCR
  confidence), which the spec's `float` cannot express.
- **`analysis` is null when no text was found:** the LLM is not called (no cost, nothing
  to analyse), and the `no_text_found` warning tells the user why.
- **Unverified items** become entries in `uncertainties`, as the spec says, after the
  model's own entries. They are written in English by the backend, whatever the output
  language; a structured "couldn't confirm" list would let the UI translate them. Revisit
  in Phase 7. Every `SourceQuote` in a response therefore has `verified: true`; the field
  states that guarantee in the contract.
- **Output language:** a form field `output_language` (ISO 639-1: en, fi, sv, uk, ru,
  et, ar; default en). The model is given the language's name in the user message, so the
  system prompt is identical on every request.

### ADR-022: The SDK's own logging and tracing are kept away from letter text

- **Context:** at DEBUG level, the Anthropic SDK logs every request's options, including
  the message bodies (checked in anthropic 2.12.0, `_base_client.py`). With
  `LOG_LEVEL=DEBUG` the root logger would pass the letter text into the logs. The SDK can
  also record OpenTelemetry spans, and the environment variable
  `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE=content` adds request content to them.
- **Decision:** `configure_logging` never lets the `anthropic` logger go below INFO, which
  also overrides the SDK's `ANTHROPIC_LOG` variable. The client is built with
  `open_telemetry=False`; this app does not use OpenTelemetry.
- **Verified:** a test sends a marked letter through the real SDK (with a fake HTTP
  transport) at DEBUG and asserts the marker is not in the log output. A second test
  lowers the SDK logger to DEBUG by hand and asserts the marker *does* appear, which shows
  the first test would catch a regression.
- **Consequences:** the SDK's request-level debug output is unavailable. What is logged
  per call: model, request ID, stop reason, input and output tokens, latency.
