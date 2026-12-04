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

`app/pipeline.py` is the only code that orders these steps.

### Asking about a letter (POST /chat)

```mermaid
flowchart TD
    request["Request: redacted letter + analysis,<br/>conversation, question"] --> redact["Redaction again<br/>letter, conversation and question"]
    redact --> search["Hybrid search<br/>previous question + question"]
    search --> gate{"Relevance gate<br/>cosine ≥ 0.81?"}
    gate -- "chunks that pass, top 5" --> sources["Sources<br/>[L1]..[Ln] letter lines, [1]..[5] guidance"]
    sources --> empty{"Anything to<br/>answer from?"}
    empty -- "no" --> refuse["Refusal written by the backend<br/>names the letter's sender"]
    empty -- "yes" --> llm["LLM, structured output<br/>answer_found + answer with markers"]
    llm -- "answer_found false" --> refuse
    llm --> check{"Every marker a<br/>provided source?"}
    check -- "no: regenerate once" --> llm
    check -- "no, twice" --> refuse
    check -- "yes" --> answer["Answer + citations<br/>(letter line or page, licence)"]
```

`app/chat/answerer.py` is the only code that orders these steps.

### Turning a letter into actions (POST /actions/ics, POST /actions/reply-draft)

```mermaid
flowchart TD
    analysis["Request: the analysis from /letters/analyze<br/>(+ redacted letter text for the draft)"] --> ics["Calendar file<br/>verified deadlines → all-day events,<br/>reminder at 09:00, 3 days before"]
    ics --> download["text/calendar download<br/>built in memory, nothing sent anywhere"]
    analysis --> redact["Redaction again<br/>every text field of the analysis"]
    redact -- "redacted analysis only, as JSON" --> llm["LLM, structured output<br/>kind + Finnish draft (+ translation)"]
    llm --> check{"Every number and placeholder<br/>in the analysis?"}
    check -- "no: regenerate once" --> llm
    check -- "no, twice" --> error["502: no draft"]
    check -- "yes" --> draft["Draft + the backend's review notice<br/>in the user's language"]
```

`app/actions/reply_draft.py` is the only code that orders the draft's steps.

### Building the knowledge base (make ingest)

```mermaid
flowchart TD
    sources["sources.yaml<br/>reviewed sites and pages"] --> fetch["Polite fetch<br/>robots.txt, 5 s per site, own user agent"]
    fetch --> clean["Clean<br/>site's content selector → title + sections by heading"]
    clean --> hash{"Content hash<br/>changed?"}
    hash -- "no" --> touch["Update fetched_at only"]
    hash -- "yes" --> chunk["Chunk<br/>by heading, 1200 chars, 200 overlap"]
    chunk --> embed["Embed locally<br/>multilingual-e5, 'passage: ' + headings + text"]
    embed --> store[("knowledge_pages +<br/>knowledge_chunks<br/>(vector + tsvector)")]
```

### Searching it (python -m app.retrieval.debug "question")

```mermaid
flowchart LR
    question["Question"] --> vector["Vector search<br/>'query: ' + question, cosine"]
    question --> keyword["Keyword search<br/>OR query, parsed with each<br/>chunk's finnish/english config"]
    vector --> rrf["Reciprocal Rank Fusion<br/>k = 60"]
    keyword --> rrf
    rrf --> results["Ranked chunks with URL,<br/>heading path, fetched_at"]
```

## Decisions

Each entry is short on purpose: the context, the decision, and what it costs. The ones that
shape the app most:

| Question | Entry |
| -------- | ----- |
| Why plain Python and not an agent framework? | ADR-001 |
| Why is the letter redacted before the LLM sees it, and where does the mapping go? | ADR-013, ADR-036 |
| How is an extracted item checked, and what happens if it cannot be confirmed? | ADR-019, ADR-020 |
| Why two searches and RRF, and why does Finnish need stemming? | ADR-027 |
| Who decides that the chat refuses? | ADR-030, ADR-031 |
| What do the evaluation numbers mean? | ADR-038 |
| Why local OCR and not a vision LLM? | ADR-039 |
| Why multilingual-e5-base and not BGE-M3? | ADR-040 |
| Why Postgres and not a separate search engine? | ADR-041 |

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
- **Consequences:** A monitor or load balancer must read the body, because the status code
  alone does not say whether the database works ([DEPLOYMENT.md](DEPLOYMENT.md)).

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
  synthetic letters only.
- **Re-checked in Phase 8** on 16 letters (`eval/measure_grounding_threshold.py`, Tesseract
  5.5.4): clean scans 92.0-95.0, phone photos 91.2-95.0, bad photos 55.1-72.6. 85 still
  separates the groups. A clean scan can still misread a character that matters: OCR read
  "FI49" as "Fl49" and "A 1" as "A1" on pages with confidence above 92.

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
  only.
- **Re-checked in Phase 8** on 16 letters: 6505 false-quote comparisons, none at or above 90,
  but the highest is now 89.2 ("Tarvitsemme kuluista lisäselvityksen." against another
  letter's "Tarvitsemme sinulta lisäselvityksen."). 90 therefore keeps almost no margin
  against near-identical official phrases. It stays, because a wrong passage can only
  show the wrong sentence: dates and amounts are read from that passage, so an invented
  value is still not confirmed unless the passage contains it. On clean scans and phone
  photos, 4 of 119 true lines fall below 90, and 5 on scanned PDFs. All of them are lines
  that redaction treated differently in the two versions of the text, not OCR errors.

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
  language. The frontend's own texts are in English too (Phase 7), so a structured list
  that the UI could translate would change nothing until the UI is translated. Every `SourceQuote` in a response therefore has `verified: true`; the field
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

### ADR-023: Reviewed sites only, fetched politely; two included before permission

- **Context:** the spec asks for a curated list of public guidance pages, and for each
  site's robots.txt and terms of use to be checked before anything is ingested.
- **Review (2026-11-21):**

  | Site | robots.txt | Terms of use for the site's text | Decision |
  | ---- | ---------- | -------------------------------- | -------- |
  | infofinland.fi | allows everything | [CC BY 4.0](https://infofinland.fi/en/open-data) for all texts, not images; credit InfoFinland.fi with a link, name the licence, say if changed | **Included** (22 pages, en + fi) |
  | vero.fi | no rules | [Not protected by copyright, free reuse](https://www.vero.fi/tietoa-verohallinnosta/yhteystiedot-ja-asiointi/asioi-verkossa/vero.fi-sisaltokuvaus-ja-sisaltojen-hyodyntaminen); crawling and indexing by machines, "AI bots" included, explicitly allowed; name and logo must not suggest endorsement | **Included** (12 pages, en + fi) |
  | kela.fi | allows guidance pages | [Free use with attribution](https://www.kela.fi/about-this-website), if the copy is kept up to date | **Included** (24 pages, en + fi) |
  | migri.fi | allows guidance pages, `Crawl-delay: 5` | [All rights reserved](https://migri.fi/en/about-this-site); use of the material goes through their communications services | **Included before permission** (12 pages, en + fi) |
  | traficom.fi | allows everything | No terms for the website's text found (only CC BY 4.0 for geodata) | **Included before permission** (14 pages, en + fi) |

- **Kela:** first left out because, in the first review, its server answered the
  ingester's HTTP client with a redirect to an empty location. Rechecked on 2026-11-21:
  the same client with the same honest user agent gets every page with status 200, so
  nothing has to be worked around. If the block comes back, those pages fail loudly and
  keep their stored version; the fetcher never changes its user agent to get through.
- **Migri and Traficom:** their terms do not grant reuse (Migri) or say nothing
  (Traficom). Talha decided on 2026-11-21 to include them anyway, because letters from
  these agencies are a large part of what the app is for, and to ask both for
  permission. Until permission is granted, the knowledge base is for local development
  and demos only, not a public deployment ([DEPLOYMENT.md](DEPLOYMENT.md)). If either refuses,
  its pages are removed from `sources.yaml`, and the next run deletes them.
- **Pages move.** Migri rebuilt its website between 2026-11-21 and 2026-12-04. Nine of its 12
  pages redirect to the new ones; three answered 404, and their addresses were replaced in
  `sources.yaml` and in the evaluation questions. The ingester reports such pages and keeps
  their stored version, so a run that exits with status 1 needs a look at `sources.yaml`.
- **Fetching rules** (`knowledge/fetcher.py`): robots.txt is read before a site's first
  page and obeyed, including our own user agent's rules. A missing robots.txt allows
  everything; a server error means "fetch nothing", as RFC 9309 requires; 401/403 also
  mean "fetch nothing" (stricter than the RFC, same as Python's robotparser). Requests
  are sequential, at least `INGEST_MIN_DELAY_SECONDS` (5, Migri's and DVV's published
  delay) apart per site, or the site's Crawl-delay if longer. The user agent comes from
  `INGEST_USER_AGENT`; whoever runs the ingester should add contact details. A redirect
  to another host is an error, because the new host's terms have not been reviewed.
- **Consequences:** every added site needs the same review, recorded in `sources.yaml`
  and here. InfoFinland's licence obliges the UI (Phase 7) to show citations with the
  source, a link, the licence, and that the text is an excerpt; each source's licence
  string is carried into the chat's citations for that. Kela's and InfoFinland's terms
  expect copies to be kept current, so `fetched_at` is stored and is updated on every
  successful run.

### ADR-024: HTML is cleaned with a per-site content selector

- **Context:** a page's guidance text sits among navigation, breadcrumbs, side menus,
  feedback boxes and banners, and every reviewed site puts some of these inside its
  content element.
- **Decision:** each organisation in `sources.yaml` names the CSS selector of its content
  element (`main`, or `[role="main"]` for Migri, whose pages have no `<main>`) and the
  selectors of its own boilerplate: hidden screen-reader labels, tables of contents,
  "Are you looking for these?" link boxes, step numbers, "Page last updated" lines, EU
  feedback boxes and banners. Navigation, scripts, forms and media are always removed.
  BeautifulSoup walks what remains in document order: a heading opens a section, every
  block element starts a paragraph, a table row becomes one "cell | cell" paragraph.
- **How the selectors were found:** by running the cleaner on sample pages of each site
  and listing very short paragraphs and headings such as "On this page", then searching
  the stored chunks of all pages, in both languages, for the same. Two found this way
  after the first ingest: InfoFinland's English pages showed the topic's Finnish name
  above the title, which became a chunk of one word ("Verokortti") that came up for
  unrelated questions, and vero.fi's step numbers became chunks reading "1".
- **Order matters:** selectors are removed in the order listed, so a selector that
  refers to another element (Traficom's `h2:has(+ ul.toc)`, the heading of its table of
  contents) must come before the selector that removes that element.
- **Why not a generic extractor** (readability, trafilatura): their heuristics decide
  what counts as content, differently from page to page and version to version. A few
  short selector lists per site are visible, testable and easy to defend.
- **Fails loudly:** if the selector matches nothing, or leaves no text, the page fails
  with an error and its stored version is kept. A redesign shows up as a failed run,
  not as empty or wrong chunks.
- **Consequences:** a new site needs its selectors worked out by looking at its HTML.
  Text placed outside the content element is lost. A `<div>` that mixes loose text and
  block children keeps both, but the loose text becomes separate paragraphs. Some link
  lists remain on purpose ("Read more" sections, Traficom's "Use our services and read
  more"): they name real services, and removing them would need selectors that match
  their heading text. Traficom's vehicle tax tables are not in the page text (only their
  titles are), so questions about exact tax amounts cannot be answered from it.

### ADR-025: Chunks follow headings; sizes are in characters, checked in tokens

- **Decision:** a chunk never crosses a heading. A section up to `CHUNK_TARGET_CHARS`
  (1200) is one chunk; a longer one is split between sentences, and each chunk after the
  first starts with up to `CHUNK_OVERLAP_CHARS` (200) of the previous chunk's last whole
  sentences. A sentence ends at `.`, `!` or `?` followed by whitespace and a capital
  letter or digit, which keeps dates (15.3.2027) and abbreviations ("esim. alla")
  together. Every chunk stores its heading path, starting with the page title.
- **Why characters:** chunking then does not depend on the embedding model's tokenizer.
  The real limit is the model's: multilingual-e5-base reads at most 512 tokens and
  silently ignores the rest. The ingester therefore counts every embedded passage's
  tokens and reports how many are over the limit.
- **Measured** on the 34 pages in `sources.yaml` and 3 more vero.fi pages seen during the
  review, with the e5 tokenizer and the passage exactly as embedded (prefix + heading
  path + text):

  | Target / overlap (chars) | Chunks | Median tokens | 95th percentile | Max | Over 512 |
  | ------------------------ | ------ | ------------- | --------------- | --- | -------- |
  | 800 / 150 | 425 | 139 | 206 | 247 | 0 |
  | **1200 / 200** | 353 | 133 | 292 | 371 | 0 |
  | 1500 / 200 | 320 | 128 | 351 | 454 | 0 |

  Most sections are short, so the median hardly moves. After Kela, Migri and Traficom
  were added (84 pages, 1138 chunks), the longest passage is 401 tokens and none is over
  512, as reported by the ingester. 1200 leaves a 141-token margin to
  the limit, which 1500 would mostly use up. The median is 4.2 characters per token, but
  it drops to 2.0 in passages full of digits (phone numbers, tables of dates), so a much
  larger target could overflow on exactly those pages.
- **Consequences:** many chunks are short (a single sentence under a small heading).
  They are kept: merging sections would mix topics. Whether short chunks hurt retrieval
  has not been measured: it would take a second knowledge base with merged sections.

### ADR-026: Two tables, a content hash, and an untyped vector column without an index

- **Schema** (`db/migrations/0002_create_knowledge_base.sql`): `knowledge_pages` holds
  what belongs to a page (URL, organisation, language, topics, title, content hash,
  embedding model, `fetched_at`); `knowledge_chunks` holds each chunk's heading path,
  text, embedding, text-search config and a generated `tsvector`. A page's chunks are
  replaced together, in one transaction.
- **Idempotent re-ingestion:** the content hash is SHA-256 over the cleaned text and
  metadata plus the chunk settings, embedding model and prefixes. If it is unchanged,
  nothing is re-embedded and only `fetched_at` moves. It is taken over the cleaned text,
  not the HTML, because the HTML changes on every request. Pages removed from
  `sources.yaml` are deleted. A page that fails keeps its previous version, and the run
  exits with status 1.
- **Embeddings:** computed locally with sentence-transformers (`EMBEDDING_MODEL`, built
  and measured with `intfloat/multilingual-e5-base`, MIT licence, 768 dimensions), so no
  text leaves the backend to be embedded; this matters in Phase 5, when user questions are
  embedded too. The e5 prefixes (`query: `, `passage: `) are required by the model card
  and are configurable for models without them. A chunk is embedded with its heading
  path in front, because "You can apply for it in MyTax" means nothing without "Tax card".
  Vectors are normalised; search uses cosine distance. `trust_remote_code` is off.
- **No fixed vector dimension, no approximate index:** the column is `vector` without a
  length, so changing `EMBEDDING_MODEL` needs no migration, and every search filters on
  the page's `embedding_model`, so vectors from different models are never compared.
  pgvector cannot build an HNSW or IVFFlat index on a column without a fixed length.
  With about a thousand chunks (1138 after Phase 4) an exact scan takes about 11 ms
  (EXPLAIN ANALYZE, top 20) and returns
  the true nearest neighbours. An index becomes worth adding (with a fixed dimension)
  somewhere in the tens of thousands of chunks.
- **Same language works far better than across languages.** A smoke test with the real
  model on 36 passages (the Finnish and English vero.fi back-tax payment pages, plus
  housing-allowance and residence-permit pages) put the right section first for
  "Milloin jäännösvero pitää maksaa?" (Finnish page) and for "When is the due date of my
  back tax?" (English page, "Due dates during 2026"). For the English question, the first
  passage of the *Finnish* back-tax page came only 16th. So the pages most letters are
  about are ingested in both languages, and the chat (Phase 5) cannot count on finding
  a Finnish-only page from an English question. Recall@5 per language of the question is
  in the evaluation report (ADR-038); a page counts there in either language.
- **Consequences:** the model (about 1 GB) is downloaded from Hugging Face on first use
  and cached (`model-cache` volume in Docker), and loading it takes seconds. Telemetry
  from Hugging Face's library is switched off. The model revision is not pinned, so a
  new upload of the same model ID would change vectors without changing the hash.

### ADR-027: Keyword search per chunk language, fused with vector search by RRF

- **Keyword search:** each chunk stores its page's Postgres text-search config
  (`finnish` or `english`). A question is parsed with each chunk's own config
  (`websearch_to_tsquery(c.ts_config, ...)`), so one query matches Finnish chunks by
  Finnish stems and English chunks by English stems, whatever language it is in.
  Finnish needs this: "jäännösveroa", "jäännösveron" and "jäännösvero" share one stem.
  The heading path is weighted A and the text B in `ts_rank_cd`.
- **OR, not AND:** the question's words are joined with `or`. `websearch_to_tsquery`'s
  default AND would only match chunks containing every word of a natural question, and
  usually none does. Only word characters are kept, so quotes and minus signs cannot
  change the query's meaning.
- **Fusion:** Reciprocal Rank Fusion, score = Σ 1 / (60 + rank), over the top 20 of each
  search. Cosine similarity and `ts_rank_cd` are on unrelated scales, so they cannot be
  added; RRF uses only ranks. k = 60 is the value from the paper that introduced it
  (Cormack, Clarke and Büttcher, SIGIR 2009). It has nothing else to tune, which keeps
  it explainable.
- **The relevance gate** that keeps irrelevant chunks away from the chat is not RRF: RRF
  scores are ranks, not relevance. It is built on the vector similarity and calibrated
  on questions; see ADR-030.
- **Consequences:** e5 similarities cluster between about 0.7 and 1.0 (model card FAQ), so
  absolute similarities mean little except against a threshold measured on real
  questions (ADR-030).
- **Measured** on 24 questions (`eval/reports/2026-12-04-no-llm.md`): the hybrid found a
  right page in its first 5 results for 22 questions, vector search alone for 23, keyword
  search alone for 19. The hybrid ranks right pages lower than vector search alone, mostly
  on the Finnish questions (MRR 0.63 against 0.77; English 0.88 against 0.91). Where it was
  seen to lose, two middling matches outrank the best vector result, because that one
  shares no word with the question: ranks 6 and 4 give 1/66 + 1/64, which is more than 1/61. The obvious next
  step is to give the vector list more weight. That was not done here, because a weight
  chosen on these questions could not be tested on them; it needs its own question set,
  as the relevance threshold has.

### ADR-028: SQL is tested against Postgres, opt-in, in a throwaway schema

- **Context:** full-text search with Finnish stemming, generated columns and pgvector
  cannot be faked; until Phase 3, tests never needed a database.
- **Decision:** tests that need Postgres use the `knowledge_db` fixture. It is skipped
  unless `KIRJE_TEST_DATABASE_URL` is set; when set, each test gets a new schema with all
  migrations applied, and the schema is dropped afterwards. The compose database can
  therefore be used without touching its data.
- **Consequences:** `make test` alone skips these tests (pytest lists them as skipped).
  They must be run with the variable set before a phase is committed; the README shows
  how.

### ADR-029: The chat is stateless; the browser sends the letter back each time

- **Context:** a follow-up question needs the letter and the conversation so far. The
  spec rules out storing user documents and user accounts.
- **Decision:** `POST /chat` receives the redacted letter text and analysis exactly as
  `POST /letters/analyze` returned them, the conversation so far and the question. The
  backend stores nothing between requests. Only the last `CHAT_MAX_HISTORY_MESSAGES` (6)
  messages are used; citation markers are removed from earlier answers, because their
  numbers referred to an earlier question's sources.
- **The analysis has one schema for both directions.** Because the analysis is now also
  input, FastAPI would have split its schema into `LetterAnalysis-Input` and
  `-Output` (fields with defaults are optional on input, required on output). The letter
  models set `json_schema_mode_override="serialization"` and
  `json_schema_serialization_defaults_required=True`, so there is one schema, the
  response one, and the browser can send back exactly what it received. As a side effect,
  `verified` and `currency` are now marked required in the response schema, which they
  always were in practice.
- **Of the analysis, only `sender` is used** (for the refusal message, ADR-030). The
  answer is grounded in the letter text itself; the analysis is derived from it.
- **Consequences:** each request carries the letter again (a few kilobytes) and is
  embedded, searched and redacted again. Nothing to clean up, and no session to leak.

### ADR-030: Refusal is decided in code, by a calibrated relevance gate

- **Context:** the spec asks the chat to refuse when the sources do not support an
  answer, decided in code and not left to the LLM alone.
- **Decision, in order** (`chat/answerer.py`):
  1. Knowledge-base chunks reach the LLM only if their cosine similarity to the question
     is at least `RETRIEVAL_MIN_SIMILARITY` (0.81). The gate filters all fused candidates
     first and then takes the top 5 by RRF, so a strong match that only vector search
     found is not crowded out by weak keyword matches (seen with a Finnish Migri
     question in Phase 4: the best chunk, similarity 0.851, had no keyword match and fell
     out of the hybrid top 3). Keyword-only candidates have no similarity and are dropped.
  2. If the letter has no text and no chunk passes, the backend refuses without calling
     the LLM (`no_sources`).
  3. The LLM must answer `answer_found` first; `false` is a refusal (`not_in_sources`).
  4. The citation check (ADR-031); a second failure is a refusal (`invalid_citations`).
  Every refusal's text comes from `chat/refusals.py`, in the output language, and names
  the letter's sender as the one to ask, never the model's own words or invented
  contact details.
- **Calibration** (`eval/measure_relevance_threshold.py`, questions in
  `eval/relevance_calibration.yaml`, kept apart from Phase 8's evaluation questions so the
  threshold is not tuned on its own test). Top-1 cosine similarity per question:

  | Group | Questions | Min | Median | Max |
  | ----- | --------- | --- | ------ | --- |
  | Answerable from the knowledge base (en + fi) | 24 | 0.828 | 0.882 | 0.920 |
  | Unrelated (recipes, sports, weather) | 9 | 0.744 | 0.773 | 0.796 |
  | Near misses (citizenship, driving licence, passport: not ingested) | 7 | 0.804 | 0.851 | 0.876 |

  0.81 lies in the gap between unrelated (≤ 0.796) and answerable (≥ 0.828): at 0.81 all
  24 answerable questions pass and none of the unrelated ones. Near misses pass (6 of 7):
  similarity cannot tell "how do I apply for citizenship" from the pages about residence
  permits next to it, so for those the LLM's `answer_found` is the safeguard. The
  sample is small. On Phase 8's own questions the gate let guidance through for 24 of 24
  questions that a page answers, and for 2 of 12 that nothing answers (ADR-038).
- **Why the letter is not gated the same way:** measured on the four fixture letters,
  the best similarity between a question and any line of the letter is 0.768–0.849 for
  questions about the letter, 0.787–0.835 for generic ones ("What does this letter
  mean?") and 0.728–0.822 for unrelated questions. The groups overlap, so any threshold
  either refuses real questions about the letter or lets unrelated ones through. The
  letter is therefore always given to the LLM, and the code's hold on letter answers is
  the citation check: an answer must cite specific letter lines that exist.
- **Follow-ups:** the search query is the user's previous message plus the question. On
  three checked follow-ups this turned "What if I miss one of them?" from no chunk
  passing the gate into five relevant Vero chunks, and a deliberate change of topic
  still found its own pages first. Answers are not added: they would pull the search
  towards whatever was cited last.
- **Consequences:** an unrelated question about a letter costs one LLM call (the letter
  is always a source). Generic questions about the letter can let a few marginal chunks
  through (0.81–0.83), which the model then has to ignore. The threshold belongs to
  `intfloat/multilingual-e5-base`; another model needs the measurement run again.

### ADR-031: Citations point at letter lines and numbered passages, and are checked

- **Decision:** the letter is shown to the model line by line as `[L1]`..`[Ln]`
  (non-empty lines), the guidance as `<source id="1">`..`<source id="5">`. The model cites
  `[L3]` or `[2]` after each claim. `chat/citation_check.py` finds every bracketed token
  and rejects the answer if a marker refers to a source that was not provided, if a
  citation is written in another form (`[L]`, `[1, 2]`, `[1–3]`), or if nothing is cited
  at all. Redaction placeholders (`[NAME_1]`) are not citations. On a problem, the
  answer is regenerated once, with the problems and the valid IDs added to the prompt;
  a second failure is refused.
- **Why lines:** a letter citation then points at exact text the UI can highlight
  (Phase 7), and checking it needs no fuzzy matching. Lines are the one unit both ways of
  reading a letter keep: a PDF text layer has no blank lines between paragraphs, OCR
  output does. Each citation in the response carries its line number and text, or the
  page's URL, organisation, heading path, excerpt, licence and `fetched_at`, which
  InfoFinland's CC BY licence requires the UI to show.
- **What it does not check:** that the cited source supports the claim next to it. That
  is faithfulness, which the evaluation estimates with an LLM judge (ADR-038).
- **Consequences:** a valid-looking answer with wrong citations passes. A bracketed
  number that is not a citation (a law's number in brackets) fails the check, so the
  prompt reserves square brackets for citations and placeholders.

### ADR-032: Everything the chat sends to the LLM is redacted again

- **Context:** the question and the conversation are typed by the user and may contain
  a name or an identity code. The letter text comes from the browser, which the server
  should not have to trust.
- **Decision:** the letter text, the last messages and the question go through the
  redactor together, in one call, before anything else (search included). Two changes
  to the redactor make that safe on text that already has placeholders: existing
  placeholders are never redacted again, and new ones are numbered after the highest
  number already used for their type, so the question's name becomes `[NAME_2]` when the
  letter already has `[NAME_1]`. The response returns the new placeholders' mapping so
  the browser can show the real values.
- **Verified:** redacting the redacted text of all 20 fixture files a second time, with
  the real spaCy model, changed none of them and created no placeholder, so the line
  numbers the browser counts match the ones the model cited. A test sends a question
  with a fictional identity code and email and checks they reach neither the (fake) LLM
  nor the logs.
- **Consequences:** a spaCy pass over the letter on every question: measured 8 ms for a
  fixture letter and 40 ms for ten times its length. A name that is `[NAME_1]` in the letter becomes a new placeholder if the user
  types it, because the browser's mapping is not sent back; the model then cannot tell
  they are the same person. The browser keeps the user's own words in the history, so a
  value typed in an earlier message is redacted again on every request; that is
  consistent within one request, which is all the model sees.

### ADR-033: Deadlines become floating all-day events with a 09:00 reminder

- **Context:** the spec asks for the verified deadlines as a .ics file with a reminder
  three days before, the number of days configurable.
- **Decision** (`actions/ics.py`, icalendar 7.3.2):
  - One all-day event per verified deadline (`DTSTART;VALUE=DATE`, exclusive `DTEND` the
    next day), with no time zone. "Viimeistään 15.3.2027" names a day, not a moment, and a
    floating date stays on 15 March in any time zone the user's calendar uses.
  - One `DISPLAY` reminder at 09:00, `ICS_REMINDER_DAYS_BEFORE` days before (default 3,
    0–60). A relative trigger on an all-day event counts from the start of its day, so
    "3 days before" alone would fire at midnight; the trigger is −3 days + 9 hours,
    written `-P2DT15H`.
  - Every word comes from the analysis: the summary is "sender: description", the notes
    are the actions whose `deadline_ref` points at the deadline, then the letter's own
    sentence in quotes. There is no fixed text, so nothing to translate or get wrong.
  - The UID is a SHA-256 of date, description and quote (`…@kirje.invalid`): importing
    the same file again updates the events instead of duplicating them. Including the
    description keeps two deadlines quoted from one sentence apart.
  - `TRANSP:TRANSPARENT`, so a deadline does not mark the day as busy; `METHOD:PUBLISH`,
    so clients treat the file as a calendar to import, not an invitation to answer.
  - Deadlines whose quote is not verified are left out (in a real response there are
    none); an analysis with no verified deadline is a 422.
- **Placeholders:** the backend writes the text it is sent. With the redacted analysis,
  the calendar shows `[IBAN_1]` where the account number is. The browser can put the
  original values back before sending, since nothing here leaves the server and nothing
  is logged; the browser does so only if the user asks for it (ADR-036).
- **Verified:** the tests read the file back with icalendar's parser (dates, trigger,
  text with commas and semicolons, the alarm falling on 12 March at 09:00 for a 15 March
  deadline). **Not yet verified:** importing it into Google Calendar or Apple Calendar,
  and whether each app keeps the reminder on import.
- **Consequences:** past deadlines are exported too (the frontend shows days remaining
  and can leave them out).

### ADR-034: The reply draft is built from the redacted analysis, and its numbers are checked

- **Context:** the spec asks for a short, polite reply or next-step checklist, in Finnish
  and the user's language, built from the analysis and marked as a draft. The user may
  send it to an agency or follow it, so an invented reference number or amount is the
  worst error the draft can contain.
- **Decision** (`actions/reply_draft.py`):
  1. **Redact again.** Every text field of the analysis goes through the redactor, as in
     ADR-032: the analysis comes from the browser, and a Phase 7 frontend that shows
     original values could send them back. The letter's redacted text is part of the same
     redaction call only so that a new placeholder continues the letter's numbering
     (otherwise a new `[NAME_1]` could collide with the letter's); it is not sent to the
     LLM. `analysis_texts.map_texts` lists the text fields once, for both the redaction
     and the check.
  2. **The LLM decides the kind first:** `reply` when the letter asks the recipient to
     answer or send information or documents, `checklist` otherwise. It writes the draft
     in Finnish, and a translation into the user's language. Two schemas
     (`FinnishDraft`, `TranslatedDraft`) instead of a nullable translation, so a
     translation cannot be missing when needed or written when not.
  3. **Check the numbers in code** (`actions/draft_check.py`). Every run of digits in the
     draft (outside placeholders) must equal, as an integer, a number of the analysis:
     the digit runs of its text, the day, month and year of each deadline, the whole and
     decimal parts of each amount, and each reference number without spaces. Every
     placeholder must occur in the analysis. On a problem the draft is regenerated once
     with the problems listed; a second failure is a 502, not a draft with an invented
     number. The prompt forbids dating the draft and numbering steps, the two ways a
     correct draft would otherwise contain numbers of its own.
  4. **Mark it.** The response carries a review notice written by the backend in the
     user's language (`actions/review_notices.py`, like the chat's refusals), which the UI
     must show. Fill-ins the user must supply (their name, the attachments) are written
     in parentheses.
- **Why the analysis and not the letter:** the spec says so, and the analysis is the
  verified part of the letter: every item in it was found in the text. The draft cannot
  pick up an unverified detail the extraction left out.
- **What the check cannot catch:** numbers written as words, right numbers in the wrong
  place, invented facts without digits (an office name, a claim about the recipient).
  The prompt forbids those; the review notice tells the user to check.
- **Consequences:** one or two LLM calls per draft; the browser sends the letter text
  along with the analysis (a few kilobytes). None of the review notices' translations
  has been checked by a native speaker yet.

### ADR-035: The analysis lives in the tab's memory only

- **Context:** the upload page and the results page (`/letter`) are separate routes, so
  the analysis must outlive the navigation between them. It holds the placeholder
  mapping, which is the user's real personal data (ADR-013).
- **Decision:** `lib/letter-store.ts` keeps the current analysis in a module-level
  variable, read through React's `useSyncExternalStore`. It is never put in the URL,
  cookies, `localStorage` or `sessionStorage`. Client-side navigation keeps it; a reload,
  a new tab or closing the tab loses it.
- **Why not browser storage:** `sessionStorage` would survive a reload, but browsers may
  write it to disk to restore the session after a restart, and `localStorage` keeps it
  until it is deleted. A URL would put the data in the history and in server logs.
- **Why not a React context:** a context needs a provider component in the root layout
  for one value with one writer. The module and the hook are the whole mechanism.
- **Consequences:** reloading `/letter` shows an empty state with a link back to the
  upload page; the letter must be analysed again (another LLM call).

### ADR-036: The browser puts the real values back, except in the calendar file

- **Context:** everything that comes from the LLM contains placeholders. The user should
  see the real values, and also see which values the AI never received.
- **Decision:** `lib/placeholders.ts` is the only code that resolves placeholders, and
  `RestoredText` marks each restored value "hidden from AI". Requests to the backend
  always carry the texts as they were returned, with placeholders.
- **The calendar file is the exception the user can choose.** Calendars usually sync to a
  cloud service, so the file keeps placeholders such as `[IBAN_1]` unless the user ticks
  a box, which is only shown when the file would contain any.
- **Chat placeholders:** each answer brings the placeholders created for its question. An
  answer can also repeat one from an earlier answer, so the page resolves an answer with
  the letter's mapping plus all answers' up to that one, newest first. That is safe
  because the backend numbers new placeholders after the highest number in the texts it
  was sent (ADR-032).
- **Consequences:** importing the calendar file once with and once without the real
  values gives two events per deadline, because the event's UID includes its text.

### ADR-037: "Show in letter" searches the redacted text, when the user asks

- **Decision:** source quotes and cited line numbers refer to `redacted_text`, so
  `lib/letter-text.ts` looks them up there, before the real values are put back. A quote's
  words may be separated by any whitespace, because the backend collapses it. Lines are
  counted as the backend counts them (non-empty lines, from 1).
- **On click, not on hover:** hovering does not exist on a touch screen or a keyboard.
  Focus moves to the highlighted text, so a screen reader reads it out, and a button
  leads back to the item.
- **Verified** in Chrome with the whole stack running and the Anthropic API replaced by a
  local stub with fixed answers (there was no API key): upload, analysis, highlighting,
  both calendar files, the reply draft, and answered and refused questions. axe-core found
  no accessibility violations on either page, in light and dark mode.
- **Consequences:** a quote that occurs twice is highlighted at its first place.

### ADR-038: The evaluation runs the app's own code and reports whatever comes out

- **Decision:** `make eval` (`eval/run_eval.py`) runs the same pipeline, search and answerer
  as the API on fictional data, and writes a markdown report to `eval/reports/`. Token
  counts, verified quotes and rejected citations are read from the log lines the app
  writes anyway, so nothing in the app exists only for the evaluation.
- **Data:** 16 letters with gold data (`eval/fixtures/letters/*.gold.json`) and 44 questions
  (`eval/questions.yaml`): 24 that a guidance page answers, 8 that the letter answers, 12 to
  refuse. All were written before the first run. The expected pages were chosen by reading
  the stored text, not from search results, and no question was used to choose the
  relevance threshold.
- **What the numbers mean:**

  | Measure | Definition |
  | ------- | ---------- |
  | Precision, recall | Per field. Deadlines match by date or by their place in the letter, actions by place, amounts by value, reference numbers by their digits. Optional gold items count neither way. |
  | Exact dates | Of the deadlines found, how many have exactly the right date. |
  | Grounding rate | Of the items the LLM extracted, how many were verified in the letter. |
  | Recall@5, MRR | A question counts as found if a passage of a page that answers it is in the first 5. |
  | Valid citations | Of the answers the LLM wrote, how many cited only real sources at the first attempt. Users never see the others: they are regenerated or refused (ADR-031). |
  | Faithfulness | The share of an answer's claims that an LLM judge finds in the letter or in the cited passages. |

- **The judge** (`eval/judge_answer.md`) lists the claims of an answer and marks each as
  supported or not. It is an LLM and makes mistakes; by default it is also the model that
  wrote the answer (`--judge-model` picks another). It does not check that the marker next
  to a claim is the right one, or that the answer is complete. Nobody has rated the same
  answers by hand, so its accuracy is unknown; the report lists every claim it rejects.
- **Limits:** the samples are small, so one question is 4 percentage points of recall. The
  letters are short, clean and written for this project; real ones are longer and messier.
  Recall counts pages, not passages: the right page's wrong section counts as found.
  Duplicates of a right item are not counted as mistakes.
- **Not run yet:** letter analysis and chat need the LLM, and there has been no working API
  key. `make eval ARGS=--skip-llm` runs the rest; the report says which parts were not run.
  The LLM parts were tried only against a local stub with fixed answers, to check that they
  run. Those numbers mean nothing and were not kept.

### ADR-039: Letters are read by local OCR, not by a vision LLM

- **Context:** a vision LLM could read the photo of a letter directly, and would see its
  layout, which OCR loses.
- **Decision:** Tesseract, inside the backend. An image cannot be redacted before someone has
  read it, so a vision LLM would receive the identity codes, names and account numbers that
  ADR-013 keeps from it. It would also leave nothing to check its answers against: grounding
  (ADR-019) compares them with text that the LLM did not write.
- **Consequences:** tables and columns become lines of text, and bad photos are misread. A
  misreading can also hide personal data from redaction (PRIVACY.md, known gaps). Pages with
  low OCR confidence get a warning. An opt-in vision mode is the spec's optional Phase 10,
  and is not built.

### ADR-040: multilingual-e5-base for embeddings, not BGE-M3

- **Context:** both run locally, handle Finnish and English, and have the MIT licence.

  | | multilingual-e5-base | BGE-M3 |
  | --- | --- | --- |
  | Model file | 1.1 GB | 2.3 GB |
  | Vector length | 768 | 1024 |
  | Longest text | 512 tokens | 8192 tokens |
  | Prefixes for questions and passages | needed | not needed |
  | Keyword-like (sparse) vectors | no | yes |

  (From the files and model cards on Hugging Face, read 2026-12-04.)
- **Decision:** e5-base. It needs half the memory on a server without a GPU. The main gain of
  BGE-M3, long texts, is not used: the longest passage is 401 tokens (ADR-025). Its sparse
  vectors would overlap with the keyword search Postgres already does.
- **Consequences:** **BGE-M3 was not measured here**, so it may well find more. To try it,
  set `EMBEDDING_MODEL`, empty both prefixes, ingest again, measure the relevance threshold
  again (ADR-030), and compare with `make eval ARGS=--skip-llm`.

### ADR-041: Postgres searches both ways; no separate search engine

- **Context:** a search engine such as Elasticsearch ranks keywords better. Postgres'
  `ts_rank_cd` ignores how rare a word is across all pages, which BM25 takes into account.
- **Decision:** Postgres full-text search and pgvector, in the database the app has anyway.
  A chunk's text, vector and stems are in one row, so a page is replaced in one transaction
  and the two searches can never disagree about what exists. There is one service to run,
  secure and back up. At about 1200 chunks, both searches together take about 0.05 s, embedding
  the question included.
- **Consequences:** keyword search alone is the weakest part of retrieval (recall@5 0.79, ADR-027).
  Its Finnish stemmer cuts endings but does not split compounds: "asumistuki" does not match
  "tuki". A search engine with a Finnish compound splitter would be worth trying if keyword
  search turns out to limit the answers.

### ADR-042: Every request gets an ID and one log line, without the IP address

- **Context:** to see what a request cost, and to find the logs of one that failed, without
  logging anything about the user.
- **Decision:** `app/api/request_log.py` gives each request a random ID. It is on every log
  line of that request and in the `X-Request-ID` response header. One line at the end has
  the method, path, status, latency, LLM calls, tokens and estimated cost. The ID travels in a
  context variable (`app/request_context.py`), so the pipeline does not know about HTTP.
- **Cost** is tokens times the prices in the settings (`LLM_INPUT_PRICE_USD`,
  `LLM_OUTPUT_PRICE_USD`). Nothing checks them: **update them by hand** when the model or the
  prices change. The provider's invoice is what counts.
- **uvicorn's access log is off:** it repeated this line and wrote the client's IP address.
- **Consequences:** abuse cannot be traced to an address from the backend's logs. Tokens of a
  call that failed on the way back are not counted.

### ADR-043: The API limits requests per client, and the browsers that may call it

- **Context:** a letter costs seconds of OCR and a paid LLM call; a question or a draft costs a
  paid call. There are no user accounts.
- **Decision:** one client (IP address) may send 10 letters, questions and drafts a minute,
  together (`RATE_LIMIT_PER_MINUTE`). After that the API answers 429 with `Retry-After`.
  The check is a middleware (`app/api/rate_limit.py`), because FastAPI reads the whole body
  before anything else could refuse it. Counts are kept in memory and cleared every minute.
- **CORS:** only the origins in `CORS_ORIGINS`, and only GET and POST with a `Content-Type`
  header. The app does not start if `CORS_ORIGINS` contains `*`.
- **Consequences:** people behind one address, such as a library's network, share a limit.
  Someone with many addresses gets around it, so the LLM account also needs a spending limit.
  Around the change of minute a client can send twice the limit. With several backend
  processes, each would allow the full limit; the app runs one. Behind a reverse proxy,
  uvicorn must know the proxy's address, or everyone shares one limit
  ([DEPLOYMENT.md](DEPLOYMENT.md)).
