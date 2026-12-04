# Deployment notes

**Kirje has not been deployed anywhere.** These notes are for putting it on one server in the
EU with Docker Compose. Parts marked *not tried* are untested.

## Before anyone else can use it

1. **Take out Migri and Traficom, or get their permission.** Neither has allowed their pages to
   be reused (ADR-023). Remove them from `backend/app/knowledge/sources.yaml`, rebuild, and
   ingest again; that deletes the stored pages.
2. **Decide about the LLM's region.** An EU server does not keep the letters in the EU: the
   redacted text goes to Anthropic's API, which has no EU option (PRIVACY.md, "The LLM
   provider"). Redaction misses some names. Letters are personal data, so a public service
   needs a privacy notice, and advice from someone who knows GDPR.
3. **Protect the LLM budget.** There are no user accounts: whoever finds the address can use the
   app. The rate limit (ADR-043) slows one client down but does not cap the total. Set a spending
   limit on the LLM account, and ask for a password in the reverse proxy.

## The server

| Needs | Why |
| ----- | --- |
| 4 GB of memory | The embedding model, the name model and OCR run inside the backend. It used 1.6 GB after reading a letter, and 2.8 GB while ingesting at the same time |
| About 8 GB of disk | Images (4 GB), the embedding model (1.1 GB) and the database |
| Docker with Compose v2 | Runs all three services |
| Ports 80 and 443 open, nothing else | The services listen on 127.0.0.1; only a reverse proxy on the same server reaches them |

```sh
docker compose up --build -d
docker compose exec backend python -m app.knowledge.ingest
```

Run the same two commands to update. The first start downloads the embedding model (1.1 GB), and
the backend does not answer until that is done. Ingesting takes about 10 minutes. Add `restart: unless-stopped` to each service if they
should come back after a reboot.

## The reverse proxy

Any proxy works if it does the following (*not tried* with a particular one):

| It must | Because |
| ------- | ------- |
| Serve HTTPS | Letters and their real values travel between the browser and the backend |
| Send `/api/...` to port 8000 without the `/api`, and everything else to port 3000 | One address for both means the browser also sends the proxy's password to the API |
| Add the client's address to `X-Forwarded-For` | The rate limit counts by it |
| Accept request bodies of 11 MB | The backend accepts files of 10 MB |
| Wait several minutes for an answer | One LLM request may take 2 minutes, and a failed one is retried |
| Log no IP addresses, or delete its logs soon | The backend logs none (ADR-042) |

Then set these in `.env`, and rebuild, because the frontend contains its API address:

| Setting | Value |
| ------- | ----- |
| `CORS_ORIGINS` | `https://your.domain` |
| `NEXT_PUBLIC_API_URL` | `https://your.domain/api` |
| `FORWARDED_ALLOW_IPS` | The address the proxy's requests come from, as the backend sees it: the `Gateway` in `docker network inspect kirje_default`. Without it, all users share one rate limit |

`FORWARDED_ALLOW_IPS` was tried on Docker Desktop, with requests that carried the header as a
proxy would send it: each client had its own limit, and forging an address did not help. Do not
set it to `*`. uvicorn then believes the first address in the header, which the client can choose.

## Running it

- **Health:** `GET /health` answers 200 even when the database is down. A monitor must check that
  the body says `"status": "ok"`.
- **Cost:** add up `estimated_cost_usd` in the "Request finished" log lines. Update the prices in
  `.env` by hand when the model or its prices change.
- **Logs:** `docker compose logs backend`, one JSON object per line. They hold no letter text.
  Docker keeps them without a size limit unless its `max-size` log option is set.
- **Backups:** none needed. The database holds only public guidance, which ingesting again restores.
