# Privacy

What data goes where, what is redacted, and what is stored. This file is updated in
every phase that changes the data flow.

## Current state (Phase 2)

The backend accepts an uploaded letter, extracts its text, and replaces personal data
with placeholders. Nothing is sent to an LLM yet (Phase 3), and nothing from the letter
is stored.

### Data flow

| Data | Where it goes | How long it is kept |
| ---- | ------------- | ------------------- |
| Uploaded file (PDF, PNG or JPEG) | Backend memory. Uploads over 1 MB are spooled by Starlette into a temporary file that has no visible name (ADR-011), in `/tmp` | Until the response is sent; the file is closed and freed then |
| Decoded page images | Backend memory | Until the response is sent |
| Page image handed to Tesseract | A temporary file `/tmp/tess_*`, deleted by pytesseract in a `finally` block | The duration of one OCR run |
| Extracted text, before redaction | Backend memory only; never returned, logged or sent anywhere | Until the response is sent |
| Redacted text | The HTTP response to the user's browser. From Phase 3 also the LLM provider | Not kept by the backend |
| Placeholder mapping (placeholder to original value) | The HTTP response to the user's browser only, so it can show the real values | Not kept by the backend; never logged |
| Backend logs | Docker's log storage on the host | Until the container's logs are removed |
| Client IP address and request path, in uvicorn's access log lines | Same as above | Same as above |
| Database migration records (`schema_migrations`) | The Postgres volume `kirje_db-data` | Until the volume is deleted |
| Next.js usage telemetry | Not sent from the Docker image (`NEXT_TELEMETRY_DISABLED=1`). Sent by local `npm run dev` unless disabled with `npx next telemetry disable` | n/a |
| Web fonts | Not fetched: the frontend uses system fonts | n/a |

In Docker, `/tmp` in the backend container is an in-memory tmpfs, so the temporary files
above never reach a disk and do not survive a container restart. When the backend is
run directly on a developer machine, `/tmp` is that machine's normal disk.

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

**Verdict:** useful but not reliable enough to be the only protection for names. It is
kept, as the spec asks, and its limits are stated here. The sample is small (44 names),
so the percentages are rough.

### Known gaps

- **Names the model misses** stay in the text (see above).
- **OCR damage defeats the checksums.** A HETU or IBAN misread by OCR (one wrong
  character) fails its checksum and is not redacted. The checksum is what keeps case
  numbers and reference numbers from being redacted by mistake; the trade-off is
  deliberate. Low-confidence pages are flagged with a warning.
- **Addresses written inline** in a sentence, or without a postal-code line, are not
  detected.
- **Other identifiers** are not detected: passport numbers, vehicle registration plates,
  customer numbers, dates of birth written on their own, and business IDs of sole
  traders.
- **IP addresses in access logs.** An IP address is personal data under GDPR. Phase 9
  (structured logs with request IDs) will decide whether to drop or truncate it.

## Planned (later phases)

- **Phase 3:** only redacted text is sent to the LLM provider; this file will link the
  provider's published data-retention policy.
