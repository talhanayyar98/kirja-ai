# Kirje

Official letters in Finland are written in formal Finnish, and they come with deadlines. If you
do not read Finnish well, it is easy to miss what a letter from Vero, Kela, Migri or
Traficom asks you to do, and by when.

Kirje (Finnish for "letter") explains such a letter. You upload a photo or a PDF, and get:

- a plain-language summary in English, Finnish, Swedish, Ukrainian, Russian, Estonian or Arabic;
- the deadlines, amounts, reference numbers and things to do, each linked to the sentence
  in the letter it came from;
- a chat that answers only from the letter and public agency guidance, with citations, and
  says so when it does not know;
- a calendar file with the deadlines, and a draft reply or checklist in Finnish.

Not legal or financial advice. Always check with the agency.

<!-- TODO(Talha): record the demo, save it as docs/demo.gif and replace the next line with
![Uploading a letter and asking about it](docs/demo.gif) -->
*Demo GIF: not recorded yet.*

> **Status:** everything is built, but **the LLM steps have never run with a real model**,
> because there has been no working API key yet. They are tested with a fake LLM only. Reading,
> redaction, search, the calendar file and the web app have all been run for real.

## How it works

```mermaid
flowchart LR
    letter["Photo or PDF"] --> web["Web app<br/>Next.js"]
    web --> ocr

    subgraph backend["Backend: FastAPI"]
        ocr["Read<br/>PDF text or local OCR"] --> redact["Redact<br/>personal data → placeholders"]
        redact --> extract["Extract and answer"]
        extract --> check["Check<br/>quotes, dates, amounts, citations"]
        search["Search the guidance<br/>by meaning and by keyword"] --> extract
    end

    extract <-- "redacted text only" --> llm["LLM<br/>Anthropic API"]
    db[("PostgreSQL + pgvector<br/>84 public guidance pages")] --> search
    check --> web
```

1. **Read.** A PDF's own text is used if it has any; otherwise Tesseract reads the page inside
   the backend. The file is not stored.
2. **Redact.** Identity codes, account numbers, names, addresses, phone numbers and emails
   become placeholders such as `[IBAN_1]`. Only the browser gets the real values back.
3. **Extract.** The LLM returns the deadlines, amounts and actions, each with a quote.
4. **Check.** The backend looks for every quote in the letter, and reads dates and amounts
   from the letter itself. What it cannot confirm is shown as uncertain, not as a fact.

Diagrams of each step are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), and where every
piece of data goes is in [docs/PRIVACY.md](docs/PRIVACY.md).

## Design decisions

| Decision | Why |
| -------- | --- |
| Redact before the LLM | An external service should not see who the letter is about. Placeholders keep the text understandable. |
| Local OCR, not a vision LLM | An image cannot be redacted before it has been read. The text also gives something to check the LLM's answers against. |
| The code decides, not the LLM | Quotes, dates, citations and refusals are checked in code, so a confident wrong answer does not get through as a fact. |
| Two searches, joined by rank (RRF) | Embeddings find the meaning, keywords find exact terms. Postgres' Finnish stemming matches "jäännösveroa" to "jäännösvero". |
| Postgres for everything | One database for vectors and keywords, and one service less to run. |
| `multilingual-e5-base` embeddings | Runs on a normal CPU, and handles Finnish and English. |
| Plain Python, no agent framework | The steps are fixed. Each can be read, tested and explained on its own. |
| Types generated from the API | The frontend and the backend cannot drift apart unnoticed. |

The reasons in full, with measurements and what each decision costs, are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#decisions).

## Evaluation

`make eval` runs the app on 16 fictional letters and 44 questions whose right answers were
written down first. What has been measured so far needs no LLM
([report](backend/eval/reports/2026-12-04-no-llm.md)):

| Search, on 24 questions | A right page in the first 5 results | MRR (1 = always first) |
| ----------------------- | ----------------------------------- | ---------------------- |
| By meaning only (vectors) | 96% | 0.86 |
| By keyword only | 79% | 0.65 |
| Both (what the app uses) | 92% | 0.79 |

| Not measured yet (needs the LLM) | |
| -------------------------------- | --- |
| Deadlines, amounts and actions: precision, recall, exact dates | not run |
| Share of the LLM's quotes found in the letter | not run |
| Chat: valid citations, correct refusals, faithfulness | not run |

**On these questions, searching by meaning alone does slightly better than the combination**,
mostly in Finnish. The sample is small (one question is 4 percentage points), and changing the
search to fit these questions would make them useless as a test. The next step is a separate
set of questions to choose the weights on ([ADR-027](docs/ARCHITECTURE.md)).

## Known limitations

- **No LLM result has been checked**, as described above.
- **Redaction misses some names.** In a test on fictional text, 38 of 44 names were fully
  hidden. A misread account number or email address can also slip through. What is missed is
  sent to the LLM provider.
- **The redacted text leaves the EU.** Anthropic's own API has no EU option.
- **Finnish questions find the right guidance less often** than English ones. Questions in
  other languages have not been tested, and the guidance is in Finnish and English only.
- **Only five sources of guidance:** InfoFinland, Vero, Kela, Migri and Traficom. Migri
  and Traficom have not given permission to use their pages yet, so do not put this online with
  them included.
- **Photos must be readable.** Tables become plain lines of text. Handwriting, HEIC files
  and sideways pages are not supported.
- **Importing the calendar file** into Google or Apple Calendar has not been tested.

## Run it

You need Docker with Compose v2, about 8 GB of free disk space, and an
[Anthropic API key](https://platform.claude.com/).

```sh
cp .env.example .env
```

Fill in these four values in `.env`:

| Setting | Value |
| ------- | ----- |
| `POSTGRES_PASSWORD` | Any password made of letters, digits, `-` and `_` |
| `ANTHROPIC_API_KEY` | Your key |
| `LLM_MODEL` | A model ID from Anthropic's list that supports structured outputs, such as `claude-opus-5-5` |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-base` |

Then start everything, and fill the knowledge base once, from another terminal:

```sh
docker compose up --build
docker compose exec backend python -m app.knowledge.ingest
```

The first start takes a while: it builds the images and downloads the embedding model (1.1 GB).
The app is ready when http://localhost:8000/health answers. The second command needs that, takes
about 10 minutes, and can be skipped: the app then still explains letters, but the chat can only
answer from the letter itself.

Open http://localhost:3000 and upload one of the fictional letters in
`backend/eval/fixtures/letters/`.

- The API is at http://localhost:8000, with its documentation at http://localhost:8000/docs.
- Everything listens on your own machine only. To put it on a server, read
  [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) first.
- To work on the code, see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

Third-party software and texts that ask for attribution are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
