# Privacy

What data goes where, what is redacted, and what is stored. This file is updated in
every phase that changes the data flow.

## Current state (Phase 9)

The backend accepts an uploaded letter, extracts its text locally, replaces personal data
with placeholders, and sends **only the redacted text** to an LLM (Anthropic's Messages
API) to extract deadlines, amounts and actions. Nothing from the letter is stored by the
backend.

Phase 5 adds the chat. The browser sends the redacted letter, the conversation so far and
the new question with every request; the backend stores none of it. Before anything is
searched or sent, the question, the conversation and the letter text are redacted
(again, for the letter), so a name or identity code the user types is replaced by a
placeholder too (ADR-032). The question is embedded locally to search the knowledge base.

Phase 6 adds two actions, both stateless like the chat. The calendar file
(`POST /actions/ics`) is built in memory from the analysis the browser sends and returned
as a download; nothing is sent anywhere. The reply draft (`POST /actions/reply-draft`)
sends the **analysis**, redacted again, to the LLM provider; the letter's redacted text
comes with the request only to number new placeholders and is not sent on.

Phase 4 adds a knowledge base of public guidance pages. It holds no user data: it is
built by a command-line tool from the pages listed in `sources.yaml`, and nothing a user
uploads or asks is written to it. The embedding model runs inside the backend, so text
is never sent to an outside service to be embedded.

### Data flow

| Data | Where it goes | How long it is kept |
| ---- | ------------- | ------------------- |
| Uploaded file (PDF, PNG or JPEG) | Backend memory. Uploads over 1 MB are spooled by Starlette into a temporary file that has no visible name (ADR-011), in `/tmp` | Until the response is sent; the file is closed and freed then |
| Decoded page images | Backend memory | Until the response is sent |
| Page image handed to Tesseract | A temporary file `/tmp/tess_*`, deleted by pytesseract in a `finally` block | The duration of one OCR run |
| Extracted text, before redaction | Backend memory only; never returned, logged or sent anywhere | Until the response is sent |
| Redacted text | The HTTP response to the user's browser, and the LLM provider (Anthropic), inside the extraction request | Not kept by the backend. Anthropic: see "The LLM provider" below |
| The LLM's answer (summary, quotes, descriptions) | Backend memory, then the HTTP response to the user's browser (after grounding) | Not kept by the backend; never logged |
| Placeholder mapping (placeholder to original value) | The HTTP response to the user's browser only, so it can show the real values. Never sent to the LLM | Not kept by the backend; never logged |
| Per-call LLM metadata: model, request ID, stop reason, token counts, latency; validation error *locations* (such as `amounts.0.currency`); the number of days a deadline date was corrected by | Backend logs | Same as backend logs |
| Backend logs | Docker's log storage on the host | Until the container's logs are removed |
| One line per request: random request ID, method, path, status, latency, token counts, estimated cost | Backend logs. No IP address: uvicorn's access log, which has it, is switched off (ADR-042) | Same as above |
| Client IP address, for the rate limit | Backend memory, with a count next to it. Never logged | Dropped at the first limited request after the minute ends (ADR-043) |
| Database migration records (`schema_migrations`) | The Postgres volume `kirje_db-data` | Until the volume is deleted |
| Next.js usage telemetry | Not sent from the Docker image (`NEXT_TELEMETRY_DISABLED=1`). Sent by local `npm run dev` unless disabled with `npx next telemetry disable` | n/a |
| Web fonts | Not fetched: the frontend uses system fonts | n/a |
| The analysis response in the browser, including the placeholder mapping | The tab's JavaScript memory (`frontend/src/lib/letter-store.ts`, ADR-035). Never in the URL, cookies, `localStorage` or `sessionStorage` | Until the tab is reloaded or closed, or another letter is analysed |
| The chat conversation, the reply draft and the ticks in the checklist | The results page's memory. The conversation is sent to the backend with each question (see the chat rows below) | Until the user leaves the results page |
| Knowledge base: public guidance pages, their chunks and embeddings | The Postgres volume `kirje_db-data` (`knowledge_pages`, `knowledge_chunks`) | Until the page leaves `sources.yaml` and ingestion runs again, or the volume is deleted |
| Ingestion requests to infofinland.fi, vero.fi, kela.fi, migri.fi and traficom.fi | Those sites see the server's IP address and the `INGEST_USER_AGENT` string; nothing else is sent (plain GET requests, no cookies kept between runs) | Their own logs, under their own policies |
| Embedding model download | Hugging Face sees the server's IP address when the model is first downloaded. Its library's telemetry is switched off (`HF_HUB_DISABLE_TELEMETRY=1` in the Docker image and in `make ingest`) | Model files: the `kirje_model-cache` volume, or `~/.cache/huggingface` outside Docker |
| Retrieval debug queries (`python -m app.retrieval.debug`) | Embedded locally and searched in Postgres; printed to the terminal only | Not kept |
| Chat request: redacted letter text and analysis, conversation, question | Backend memory. Redacted again; the redacted question (with the user's previous message) is embedded locally and searched in Postgres | Until the response is sent |
| Redacted letter lines, guidance passages, last 6 messages and the question | The LLM provider, inside the chat request (see below) | Not kept by the backend |
| The chat's answer and its citations | The HTTP response only | Not kept by the backend; never logged |
| Placeholders created for the question or conversation, with their original values | The HTTP response only, so the browser can show the real values | Not kept by the backend; never logged |
| Per-question chat metadata: redaction counts, number of candidate and passed chunks, their similarities, refusal reason, number of LLM attempts, citation problems by source ID (such as "[7] is not one of the sources") | Backend logs | Same as backend logs |
| Calendar request: the analysis | Backend memory; written into the .ics file returned in the HTTP response | Until the response is sent; never logged |
| The .ics file | The HTTP response only (a download in the user's browser) | Not kept by the backend |
| Per-calendar metadata: number of events, unverified deadlines skipped, reminder days | Backend logs | Same as backend logs |
| Reply-draft request: redacted letter text and analysis, output language | Backend memory. Every text field of the analysis is redacted again; the letter text only takes part in that redaction call, to number new placeholders | Until the response is sent |
| The redacted analysis (as JSON) and the output language | The LLM provider, inside the draft request (see below) | Not kept by the backend |
| The draft (Finnish and translation) | The HTTP response only | Not kept by the backend; never logged |
| Placeholders created for the analysis, with their original values (only if the analysis sent back contained personal data) | The HTTP response only | Not kept by the backend; never logged |
| Per-draft metadata: redaction counts, kind (reply or checklist), number of LLM attempts, number of unknown numbers and placeholders found (not the numbers themselves) | Backend logs | Same as backend logs |
| Embedding model update check | Every time the model is loaded (backend start, `make ingest`, the debug and eval commands), the Hugging Face library asks huggingface.co whether the model changed, even when it is cached; the "unauthenticated requests to the HF Hub" warning on each load shows the request. `HF_HUB_OFFLINE=1` stops it once the model is downloaded; it is not set by default | huggingface.co's own logs |

In Docker, `/tmp` in the backend container is an in-memory tmpfs, so the temporary files
above never reach a disk and do not survive a container restart. When the backend is
run directly on a developer machine, `/tmp` is that machine's normal disk.

### The LLM provider

The extraction request contains the extraction instructions, the output language and the
redacted letter text; nothing else about the user or the request. A chat request contains
the answering instructions, the output language, the redacted letter as numbered lines,
up to five public guidance passages, the last six messages of the conversation (redacted,
without citation markers) and the redacted question. A reply-draft request contains
the drafting instructions, the output language and the redacted analysis as JSON (the
sender, summary, deadlines, amounts, reference numbers, actions, their quotes from the
letter, and the uncertainties); not the rest of the letter. All three are sent to
Anthropic's Messages API with the key from `ANTHROPIC_API_KEY`.

- **Retention:** "For Anthropic API users, we automatically delete inputs and outputs on
  our backend within 30 days of receipt or generation". The exceptions are: services
  with longer retention under the customer's control (such as the Files API, which Kirje
  does not use), a separate agreement (for example zero data retention), retention to
  enforce the Usage Policy (flagged content: inputs and outputs up to 2 years), and
  legal requirements. Source: Anthropic Privacy Center, [How long do you store my
  organization's data?](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data)
  (page dated July 1, 2026; read 2026-11-21).
- **Training:** "we will not use your inputs or outputs from our commercial products"
  for training, unless feedback is reported or the customer opts in. Source: [Is my data
  used for model training?](https://privacy.claude.com/en/articles/7996868-is-my-data-used-for-model-training)
  (page dated August 18, 2026; read 2026-11-21).
- **Region: the redacted text leaves the EU, wherever the backend runs.** Kirje uses
  Anthropic's own API with its defaults. There, the place a request is processed can be
  "global" (the default) or "us", and data can only be stored in the US; neither has an EU
  choice. Source: [Data residency](https://platform.claude.com/docs/en/manage-claude/data-residency)
  (read 2026-12-04). On Amazon Bedrock and Google Cloud the endpoint sets the region. Using
  one of those would need a new class next to `app/llm/anthropic_provider.py`, and a check that
  the chosen model has an EU endpoint there.

These policies can change; check the linked pages before relying on them.

### What the backend does to keep letter text out of its own logs

- The letter's text, the LLM's answer and the mapping are never logged. Validation
  errors are logged by field location and error type only; a corrected deadline date is
  logged as a difference in days, not as dates.
- The Anthropic SDK logs whole requests, including the letter, at DEBUG level. Its
  logger is pinned at INFO whatever `LOG_LEVEL` says, and its OpenTelemetry tracing is
  switched off (ADR-022). A test proves the letter does not reach the logs at DEBUG.
- Tests upload the fictional Migri letter, which has every kind of personal data, and
  assert that none of it is in what the (fake) LLM receives.
- The actions log counts only. A test sends an analysis containing a fictional
  identity code and email address (as if the browser had put the original values back)
  and asserts that neither, nor the analysis or draft text, appears in the logs or in
  what the (fake) LLM receives; another asserts the calendar's text is not logged.
- The chat logs numbers and source IDs only. A test asks a question containing a
  fictional identity code and email address and asserts that neither, nor the question
  or the answer text, appears in the logs or in what the (fake) LLM receives.

### Placeholders in the calendar file

The .ics file holds the text the browser sends. With the analysis as returned, an action
such as "pay to [IBAN_1]" appears in the calendar as written. That is the default,
because calendars usually sync to a cloud service. If the user ticks "Include the values
hidden from the AI", the browser puts the original values back before asking for the file:
they then reach the backend's memory for that one request (never the LLM, never the logs)
and the user's own calendar.

### What is redacted

| Placeholder | What | How it is detected |
| ----------- | ---- | ------------------ |
| `[HETU_n]` | Finnish personal identity code | Pattern + real date + check character (DVV rules) |
| `[IBAN_n]` | Bank account number, any country | Pattern + ISO 13616 mod-97 check |
| `[EMAIL_n]` | Email address | Pattern |
| `[PHONE_n]` | Finnish phone number (+358 / 00358 / 0-prefixed) | Pattern + 7-12 digits in national form |
| `[ADDRESS_n]` | Postal address: a street line directly followed by a postal-code line | Two-line pattern |
| `[NAME_n]` | Person name | spaCy `fi_core_news_lg` named-entity model (label PERSON) |

The same value gets the same placeholder everywhere in a letter. Where detections
overlap, the checksum-validated and pattern detectors win over the name model.

**Deliberately not redacted:** payment reference numbers (Finnish viitenumero and RF
creditor references), amounts, dates and organisation names. They identify a payment or
an agency, not a person, and the user needs them; the analysis would be useless without
them. Agency IBANs, emails and phone numbers *are* redacted, because the detectors
cannot tell whose they are; the browser shows the real values back.

### How the mapping stays out of logs

- The only redaction detail logged is the number of values per type
  (`"redaction_counts": {"HETU": 1, ...}`).
- The response models that hold letter text or original values set Pydantic's
  `hide_input_in_errors`, so a validation error cannot copy a value into an error
  message or traceback.
- Tests: one uploads a fictional letter with every kind of personal data and asserts
  that none of the values appear in the captured logs. A mutation check (temporarily
  logging the mapping) made that test fail, so it does detect a leak. After uploading
  two fixture letters to the Docker container, a search of its logs found none of
  their 12 personal values.

### How well name detection works

Measured with `uv run python -m eval.measure_name_detection` on fictional data:
46 letter-style sentences (38 names, including 14 non-Finnish names and inflected
forms such as "Mikko Niemisen") and the 4 fixture letters (6 names). "Fully covered"
means one detection spans the whole name, so redaction hides all of it.

| Model | Size | Names fully covered | Partly | Missed | Precision |
| ----- | ---- | ------------------- | ------ | ------ | --------- |
| `fi_core_news_sm` (first 34 names only) | 14 MB | 28/34 (82%) | 0 | 6 | 92% sentences, 46% letters |
| `fi_core_news_md` | 69 MB | 37/44 (84%) | 0 | 7 | 97% sentences, 71% letters |
| **`fi_core_news_lg` (used)** | 231 MB | **38/44 (86%)** | 2 | 4 | 97% sentences, 83% letters |

`lg` was chosen because it missed fewer non-Finnish names (1 of 14 missed and 1
partly covered, against 4 of 14 missed for `md`), and this app is for international
residents. It needs about 76 MB more memory than `md` (306 vs 230 MB peak, measured).

**What it gets wrong (lg):**

- **Missed names:** obviously fake test names it has never seen ("Testi Testinen",
  "Teppo Testaaja") and some non-Finnish names ("Abdi Warsame"). A real recipient
  name that the model misses stays visible to the LLM.
- **Partly covered:** "Olena Kovalenko" and "Maija Esimerkki" were only partly
  detected, leaving part of the name visible.
- **False positives:** the closing phrase "Ystävällisin" ("Kind regards") is sometimes
  tagged as a name, and the street name "Aleksis Kiven [katu]" was tagged as a person.
  These hide harmless words; that is the safer direction of error.

**Phase 8, on all 16 fixture letters** (same model, 19 name occurrences, many of them the
same three fictional names): 13 fully covered, 5 partly, 1 missed. New false positives:
the Swedish "till oss" ("to us"), "Sinulle" ("to you") at the start of a sentence, and, in
one text-layer PDF, the case number "2027/45871". The last one matters: the user needs case
numbers, and the analysis cannot list one it never saw. Not fixed, because dropping every
detection that contains a digit could expose a name the model had joined to a number.

**Verdict:** useful but not reliable enough to be the only protection for names. It is
kept, as the spec asks, and its limits are stated here. The sample is small (44 names),
so the percentages are rough.

### Known gaps

Since Phase 3, every gap below means the value is **sent to the LLM provider**, not only
shown in the redacted text.

- **Names the model misses** stay in the text (see above).
- **Chat questions have the same gaps.** What the user types goes through the same
  detectors, so a name the model misses, an inline address or a passport number in a
  question is sent to the LLM provider. Short questions give spaCy little context.
- **OCR damage defeats the checksums.** A HETU or IBAN misread by OCR (one wrong
  character) fails its checksum and is not redacted. The checksum is what keeps case
  numbers and reference numbers from being redacted by mistake; the trade-off is
  deliberate. Low-confidence pages are flagged with a warning. Measured example: on the
  deliberately degraded photo of the housing company letter, OCR read the IBAN as
  "FI4Y …", which is not redacted. One misreading is corrected before the checksum: "Fl49"
  (lowercase L) for "FI49", found on a clean scan in Phase 8.
- **OCR damage defeats the email pattern too.** Found while measuring the grounding
  threshold (Phase 3): on the *scanned PDF* of the fictional housing company letter, a
  clean 300 DPI scan with no low-confidence warning, Tesseract read the "@" of
  `riikka.laaksonen@example.com` as "a" (`riikka.laaksonenaexample.com`). The email
  detector does not match it, so the address, which contains a person's name, is not
  redacted. The PNG and phone-photo versions of the same letter are read correctly and
  redacted. Not fixed yet: the fix is a privacy trade-off (a looser pattern hides more
  look-alike text, such as web addresses) and needs a decision.
- **Addresses written inline** in a sentence, or without a postal-code line, are not
  detected.
- **Other identifiers** are not detected: passport numbers, vehicle registration plates,
  customer numbers, dates of birth written on their own, and business IDs of sole
  traders.
- **IP addresses outside the backend.** The backend does not log them, but a reverse proxy
  in front of it usually does. See [DEPLOYMENT.md](DEPLOYMENT.md).
