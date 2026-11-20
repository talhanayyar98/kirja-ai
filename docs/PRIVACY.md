# Privacy

What data goes where, what is redacted, and what is stored. This file is updated in
every phase that changes the data flow.

## Current state (Phase 1)

The backend accepts an uploaded letter and returns its text. Nothing is redacted yet
(Phase 2), nothing is sent to an LLM yet (Phase 3), and nothing from the letter is stored.

### Data flow

| Data | Where it goes | How long it is kept |
| ---- | ------------- | ------------------- |
| Uploaded file (PDF, PNG or JPEG) | Backend memory. Uploads over 1 MB are spooled by Starlette into a temporary file that has no visible name (see ADR-011), in `/tmp` | Until the response is sent; the file is closed and freed then |
| Decoded page images | Backend memory | Until the response is sent |
| Page image handed to Tesseract | A temporary file `/tmp/tess_*`, deleted by pytesseract in a `finally` block | The duration of one OCR run |
| Extracted text | The HTTP response to the user's browser | Not kept by the backend |
| Backend logs | Docker's log storage on the host | Until the container's logs are removed |
| Client IP address and request path, in uvicorn's access log lines | Same as above | Same as above |
| Database migration records (`schema_migrations`) | The Postgres volume `kirje_db-data` | Until the volume is deleted |
| Next.js usage telemetry | Not sent from the Docker image (`NEXT_TELEMETRY_DISABLED=1`). Sent by local `npm run dev` unless disabled with `npx next telemetry disable` | n/a |
| Web fonts | Not fetched: the frontend uses system fonts | n/a |

In Docker, `/tmp` in the backend container is an in-memory tmpfs, so the temporary files
above never reach a disk and do not survive a container restart. When the backend is
run directly on a developer machine, `/tmp` is that machine's normal disk.

### What the logs contain about a letter

Only metadata: file type, size in bytes, page count, whether each page came from the PDF
text layer or OCR, the OCR confidence, and warning codes. The letter's text is never
logged; a test uploads a fixture and checks that its name, address, amount and reference
number do not appear in the log output.

### Known issues to resolve

- **IP addresses in access logs.** An IP address is personal data under GDPR. Phase 9
  (structured logs with request IDs) will decide whether to drop or truncate it.
- **The extracted text still contains personal data.** It goes only back to the user's
  own browser in this phase. Phase 2 adds redaction before any text reaches an LLM.

## Planned (later phases)

- **Phase 2:** the Finnish personal identity code, IBAN, phone numbers, emails, names and
  postal addresses are replaced with placeholders before any text reaches an LLM. The
  mapping back to the real values exists only for that request and is never logged.
  Name detection quality (spaCy) will be measured and reported here.
- **Phase 3:** only redacted text is sent to the LLM provider; this file will link the
  provider's published data-retention policy.
