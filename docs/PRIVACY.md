# Privacy

What data goes where, what is redacted, and what is stored. This file is updated in
every phase that changes the data flow.

## Current state (Phase 0)

The app does not accept letters yet, so it processes no personal data from users. The
table lists everything that is recorded or sent anywhere today.

| Data | Where it goes | How long it is kept |
| ---- | ------------- | ------------------- |
| Backend logs (JSON lines on stdout) | Docker's log storage on the host | Until the container's logs are removed |
| Client IP address and request path, in uvicorn's access log lines | Same as above | Same as above |
| Database migration records (`schema_migrations`) | The Postgres volume `kirje_db-data` | Until the volume is deleted |
| Next.js usage telemetry | Not sent from the Docker image (`NEXT_TELEMETRY_DISABLED=1`). Sent by local `npm run dev` unless disabled with `npx next telemetry disable` | n/a |
| Web fonts | Not fetched: the frontend uses system fonts, so no request goes to a font provider | n/a |

### Known issues to resolve

- **IP addresses in access logs.** An IP address is personal data under GDPR. Phase 9
  (structured logs with request IDs) will decide whether to drop or truncate it.

## Planned (later phases)

- **Phase 1:** uploaded files are processed in memory or a temporary directory that is
  always deleted; nothing is stored after the request.
- **Phase 2:** the Finnish personal identity code, IBAN, phone numbers, emails, names and
  postal addresses are replaced with placeholders before any text reaches an LLM. The
  mapping back to the real values exists only for that request and is never logged.
  Name detection quality (spaCy) will be measured and reported here.
- **Phase 3:** only redacted text is sent to the LLM provider; this file will link the
  provider's published data-retention policy.
