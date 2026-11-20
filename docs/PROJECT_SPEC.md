0. How you (Claude Code) must work. Read this first.

You are building a portfolio project that the owner (Talha) must be able to explain and defend line by line in a technical interview. Correctness and clarity matter more than speed or cleverness.

Working rules
Read the whole spec first. Before writing any code, reply with:
a short summary of the project in your own words,
the full plan, phase by phase,
any questions or contradictions you found in this spec. Then wait for approval.
Work one phase at a time. At the end of each phase:
run the tests and linters and show the real output,
list what was built, what was not, and any known limitations,
make a git commit with a clear message,
stop and wait for approval before the next phase.
Never claim something works unless you ran it. If you could not run something (missing API key, no Docker, etc.), say so explicitly.
No hallucinations, in code or content:
Do not invent library APIs, function signatures, CLI flags or config keys. If you are unsure, check the installed package (help(), source, --help) or its official docs before you use it.
Pin dependency versions to what actually installs. Do not write version numbers from memory.
Never hardcode LLM model IDs from memory. Read them from environment variables (LLM_MODEL, EMBEDDING_MODEL). Talha will set the values.
Never invent facts about Finnish agencies (Vero, Kela, Migri, Traficom, etc.). Every agency-related claim the app makes must come from an ingested source document, with a citation.
Test data must be clearly fictional (fake names, and fake personal ID numbers that are obviously test values). Never present generated sample letters as real.
Ask instead of guessing when a decision changes the architecture, adds a paid service, or touches privacy.
Keep it simple. No agent frameworks, no microservices beyond the two apps below, and no abstractions with only one use. Plain Python orchestration is preferred because it is readable and easy to defend.
Code style (both apps)
Small functions with one job each. Descriptive names. No clever one-liners.
Every module starts with a docstring or header comment: what it does and why it exists.
Comments explain why, not what. Add a comment wherever a design decision was made (e.g. "We redact before the LLM call because…").
Full type hints in Python. Strict TypeScript ("strict": true), no any.
Python: ruff for lint and format, pytest for tests. Frontend: ESLint, Prettier.
Configuration lives only in environment variables, loaded through one config module. Provide .env.example files. Never commit secrets.
Errors: fail loudly with clear messages. Never swallow exceptions silently.

1. Project brief

Name: Kirje (Finnish for "letter")

Problem: People living in Finland, especially internationals, regularly receive official letters in Finnish (from the Tax Administration Vero, the social insurance institution Kela, the Immigration Service Migri, the transport agency Traficom, municipalities, housing companies). They often can't tell what a letter says, what they must do, or by when. Missing a deadline can cost money or legal status.

Solution: A web app where the user uploads a photo or PDF of a letter and gets:

a plain-language explanation in their chosen language,
extracted deadlines, amounts, reference numbers and required actions, each linked to the exact sentence in the letter it came from,
a chat to ask follow-up questions, answered only from the letter plus a curated knowledge base of public agency guidance, with citations,
practical outputs: a calendar file (.ics) for the deadlines, and a draft reply or next-step checklist.

Core principles (the parts that make it defensible):

Grounded: every extracted field carries a source_quote, and the backend verifies that the quote really appears in the letter text. Ungrounded fields are dropped or flagged.
Cited: every chat answer cites its sources. If the retrieved sources don't support an answer, the app says "I don't know" instead of guessing.
Privacy first: OCR runs locally. Personal data (Finnish personal identity code, IBAN, phone, email, names) is redacted before any text is sent to an LLM. Uploaded files are not stored after processing.
Measured: an evaluation harness reports extraction accuracy, grounding rate, retrieval recall and faithfulness.

Non-goals (MVP):

No user accounts or login.
No long-term storage of user documents.
Not legal or financial advice. The UI must say so clearly.
No mobile app (the web app must be responsive). 2. Architecture
┌──────────────────────┐ HTTP/JSON ┌───────────────────────────┐
│ Next.js frontend │ ───────────────────────▶ │ FastAPI backend (Python) │
│ (App Router, TS) │ ◀─────────────────────── │ │
└──────────────────────┘ │ intake → OCR → redact → │
│ extract → ground-check │
│ retrieve → answer → cite │
└─────────────┬─────────────┘
│
┌─────────────▼─────────────┐
│ PostgreSQL + pgvector │
│ (knowledge-base chunks, │
│ embeddings, full-text) │
└───────────────────────────┘
Tech choices (and why: keep these reasons in code comments and the README)
Concern Choice Reason
Frontend Next.js (App Router) + TypeScript + Tailwind CSS Talha's main stack; fast to build a clean UI
API types openapi-typescript, generated from FastAPI's OpenAPI schema Frontend and backend types can't drift apart
Backend Python + FastAPI + Pydantic Python is where the AI/OCR ecosystem lives; Pydantic validates LLM output
Python deps uv Fast, reproducible lockfile
PDF handling pypdfium2 Permissive license (avoid PyMuPDF, which is AGPL); renders scanned pages to images
OCR Tesseract with the fin + eng language data (pytesseract) Runs locally, so raw letters never leave the server
PII redaction Regex + checksum validators, plus spaCy's Finnish pipeline for person names (evaluate its quality; document the limits) Deterministic and testable
Database PostgreSQL + pgvector One database for vector and keyword search
Keyword search Postgres full-text search with the built-in finnish and english text-search configs Finnish is heavily inflected; stemming matters
Embeddings Multilingual model from EMBEDDING_MODEL env var (start with intfloat/multilingual-e5-base via sentence-transformers; BGE-M3 is an alternative) Must handle Finnish, Swedish and English. Note: e5 models need query: / passage: prefixes; verify in the model card
Fusion Reciprocal Rank Fusion (RRF) of vector and keyword results Simple, no tuning, easy to explain
LLM Provider interface with one Anthropic implementation; model ID from LLM_MODEL Swappable; no hardcoded model names
Infra Docker Compose (db, backend, frontend) One command to run everything 3. File structure

Create this structure. Adjust only if there is a strong reason, and explain the reason.

kirje/
├── README.md # Pitch, screenshots, architecture, how to run, eval results, limitations
├── docker-compose.yml
├── .env.example
├── docs/
│ ├── PROJECT_SPEC.md # This file
│ ├── ARCHITECTURE.md # Mermaid diagrams + design decisions (ADR-style)
│ └── PRIVACY.md # What data goes where, what is redacted, what is stored
│
├── backend/
│ ├── pyproject.toml
│ ├── Dockerfile # Installs tesseract-ocr and tesseract-ocr-fin system packages
│ ├── .env.example
│ ├── app/
│ │ ├── main.py # FastAPI app factory, routers, CORS
│ │ ├── config.py # All env vars in one Pydantic Settings class
│ │ ├── logging_setup.py # Structured JSON logging
│ │ │
│ │ ├── api/ # HTTP layer only: parse request, call service, return response
│ │ │ ├── health.py
│ │ │ ├── letters.py # POST /letters/analyze
│ │ │ ├── chat.py # POST /chat
│ │ │ └── actions.py # POST /actions/ics, POST /actions/reply-draft
│ │ │
│ │ ├── schemas/ # Pydantic models for requests, responses and LLM outputs
│ │ │ ├── letter.py
│ │ │ ├── chat.py
│ │ │ └── actions.py
│ │ │
│ │ ├── intake/ # Turning uploads into clean text
│ │ │ ├── file_validation.py # Type/size checks, magic-byte sniffing
│ │ │ ├── pdf_reader.py # Text layer if present, else render pages to images
│ │ │ ├── image_preprocess.py # Grayscale, deskew, contrast (keep it modest)
│ │ │ └── ocr.py # Tesseract wrapper (fin+eng), returns text + confidence
│ │ │
│ │ ├── privacy/
│ │ │ ├── redactor.py # Orchestrates all detectors, returns redacted text + mapping
│ │ │ ├── detectors.py # HETU, IBAN, phone, email, name detectors
│ │ │ └── validators.py # Checksums: HETU mod-31, IBAN mod-97
│ │ │
│ │ ├── llm/
│ │ │ ├── provider.py # Abstract interface: complete(), complete_structured()
│ │ │ ├── anthropic_provider.py
│ │ │ └── prompts/ # Prompt templates as .md or .txt files, not inline strings
│ │ │
│ │ ├── extraction/
│ │ │ ├── extractor.py # LLM → LetterAnalysis (validated by Pydantic)
│ │ │ ├── grounding.py # Verifies every source_quote appears in the letter text
│ │ │ └── finnish_dates.py # Parse "15.3.2027", "viimeistään 15.3.2027", etc.
│ │ │
│ │ ├── knowledge/
│ │ │ ├── sources.yaml # Curated list of public URLs to ingest (see Phase 4)
│ │ │ ├── fetcher.py # Polite fetching: robots.txt, rate limit, user agent
│ │ │ ├── cleaner.py # HTML → clean text with headings kept
│ │ │ ├── chunker.py # Heading-aware chunking with overlap
│ │ │ ├── embedder.py
│ │ │ ├── repository.py # All SQL for chunks lives here
│ │ │ └── ingest.py # CLI entry point: python -m app.knowledge.ingest
│ │ │
│ │ ├── retrieval/
│ │ │ ├── vector_search.py
│ │ │ ├── keyword_search.py
│ │ │ └── hybrid.py # RRF fusion + score threshold
│ │ │
│ │ ├── chat/
│ │ │ ├── answerer.py # Retrieve → prompt → answer with [n] citations
│ │ │ └── citation_check.py # Every [n] must map to a provided source; refuse otherwise
│ │ │
│ │ ├── actions/
│ │ │ ├── ics.py # Deadlines → .ics (use the `icalendar` library)
│ │ │ └── reply_draft.py
│ │ │
│ │ └── db/
│ │ ├── session.py
│ │ └── migrations/ # Plain SQL migration files, numbered
│ │
│ ├── eval/
│ │ ├── fixtures/letters/ # FICTIONAL sample letters (.txt + rendered .png) + gold JSON
│ │ ├── questions.yaml # Q&A eval set with expected source URLs
│ │ ├── run_eval.py # Prints a table + writes eval/reports/<date>.md
│ │ └── reports/
│ │
│ └── tests/ # Mirrors app/ structure
│
└── frontend/
├── package.json
├── Dockerfile
├── .env.example # NEXT_PUBLIC_API_URL
└── src/
├── app/
│ ├── layout.tsx
│ ├── page.tsx # Landing + upload
│ └── letter/page.tsx # Results + chat (state passed via client store, not URL)
├── components/
│ ├── upload/UploadDropzone.tsx
│ ├── letter/SummaryCard.tsx
│ ├── letter/DeadlineList.tsx
│ ├── letter/AmountList.tsx
│ ├── letter/ActionChecklist.tsx
│ ├── letter/LetterTextViewer.tsx # Shows OCR text, highlights source quotes on hover
│ ├── chat/ChatPanel.tsx
│ ├── chat/CitationChip.tsx
│ └── common/Disclaimer.tsx
├── lib/
│ ├── api-client.ts # Typed fetch wrapper; the only place that calls the backend
│ ├── api-types.ts # GENERATED by openapi-typescript, do not edit by hand
│ └── letter-store.ts # Client-side state for the current analysis
└── styles/ 4. Core data contracts

Define these in backend/app/schemas/. The frontend types are generated from them.

python
class SourceQuote(BaseModel):
text: str # Exact snippet from the (redacted) letter text
verified: bool = False # Set by grounding.py, never by the LLM

class Deadline(BaseModel):
date: date # Parsed by finnish_dates.py, not trusted from the LLM alone
description: str
source: SourceQuote

class Amount(BaseModel):
value: Decimal
currency: str = "EUR"
description: str
source: SourceQuote

class RequiredAction(BaseModel):
action: str
deadline_ref: int | None # Index into deadlines, if any
source: SourceQuote

class LetterAnalysis(BaseModel):
sender: str | None # e.g. "Verohallinto", only if stated in the letter
letter_type: str | None # e.g. "tax decision", "payment reminder"
summary: str # Plain language, in the requested output language
deadlines: list[Deadline]
amounts: list[Amount]
reference_numbers: list[SourceQuote] # e.g. payment reference (viitenumero)
required_actions: list[RequiredAction]
uncertainties: list[str] # Things the model could not determine
ocr_confidence: float
redaction_counts: dict[str, int] # e.g. {"HETU": 1, "IBAN": 1}

class ChatAnswer(BaseModel):
answer: str # Contains [1], [2] markers
citations: list[Citation] # Each: id, title, url or "letter", snippet
refused: bool # True when sources were insufficient 5. Phases

Each phase lists its Definition of Done (DoD). Do not move on until the DoD is met and approved.

Phase 0: Plan and scaffold
Create the file structure, docker-compose.yml (Postgres image with pgvector, backend, frontend), .env.example files.
Backend: GET /health returns {status, db: ok|error}.
Frontend: home page that calls /health through api-client.ts and shows the status.
Set up ruff, pytest, ESLint, Prettier, and a Makefile or justfile with: dev, test, lint, gen-types, ingest, eval.
DoD: docker compose up works; the health check is visible in the browser; lint and tests pass (even if there are only trivial tests).
Phase 1: Document intake and OCR
POST /letters/analyze accepts PDF, PNG, JPG or HEIC (if HEIC support is easy; otherwise document it as unsupported). Max size comes from config.
Validate the real file type by magic bytes, not just the extension.
PDF: use the text layer if it exists and is meaningful; otherwise render pages and run OCR.
OCR with Tesseract fin+eng; return text plus mean confidence.
Files are processed in memory or in a temp dir that is always deleted (use try/finally or a context manager, with a comment explaining why).
For this phase the endpoint returns only the OCR text and confidence.
DoD: tests with fixture images and PDFs (generate fictional letters as images for this); a low-quality-photo case is handled gracefully, with a low-confidence warning.
Phase 2: PII redaction

Implement detectors with unit tests for every one, including false-positive cases:

Finnish personal identity code (henkilötunnus, HETU): DDMMYY + century sign + 3 digits + check character. Century signs: + (1800s); -, Y, X, W, V, U (1900s); A, B, C, D, E, F (2000s). Check character: the 9-digit number DDMMYYNNN mod 31, indexed into 0123456789ABCDEFHJKLMNPRSTUVWXY. Verify this against the official spec from the Digital and Population Data Services Agency (DVV) before implementing, and link the source in a comment.
IBAN: generic IBAN with mod-97 validation (Finnish IBANs start with FI).
Email and phone (Finnish formats like +358 … and 040 …).
Person names: spaCy Finnish pipeline NER. Measure it on the fixtures and write down how well it works. If it is unreliable, keep it but say so in PRIVACY.md.
Replace matches with typed placeholders ([HETU_1], [IBAN_1], [NAME_2]). Keep the mapping only in memory for that request so the UI can show original values back to the user. The mapping is never logged or sent to the LLM.
Do not redact payment reference numbers or amounts. The user needs them, and they are not personal identifiers. Explain this in a comment.
DoD: redaction tests pass; logs are verified to contain no raw PII (write a test for this).
Phase 3: Structured extraction and grounding
llm/provider.py: an interface with complete_structured(prompt, schema) -> PydanticModel. The Anthropic implementation uses the provider's structured-output or tool-use mechanism as currently documented. Check the current SDK docs; don't rely on memory.
Keep the extraction prompt in llm/prompts/extract_letter.md. Instructions to the model: only use the letter text; quote exactly; leave fields empty rather than guess; write the summary in output_language; list uncertainties.
grounding.py: for every SourceQuote, check it appears in the redacted letter text (normalise whitespace; allow a small fuzzy tolerance using rapidfuzz, and document the threshold). Unverified items are moved to uncertainties, not shown as facts.
finnish_dates.py: parse dates from the quote itself (d.m.yyyy, dd.mm.yyyy, with words like viimeistään or eräpäivä nearby). If the LLM's date disagrees with the date parsed from the quote, trust the parsed one and log the mismatch.
On a Pydantic validation failure: retry once with the error message, then return a clear error.
DoD: on the fictional fixtures, the endpoint returns a full LetterAnalysis; tests cover the grounding logic and the date parsing without calling the LLM (mock the provider).
Phase 4: Knowledge base ingestion
sources.yaml: a small, curated list (start with about 20–40 pages) of public guidance pages from InfoFinland and the relevant agencies. For each source, record the URL, organisation, language, and topic tags.
Before ingesting anything, check each site's robots.txt and terms of use. Report back to Talha what you found, and don't ingest any site whose terms seem to forbid it. Use a descriptive user agent and rate limiting.
Clean the HTML into text, keeping headings. Chunk by heading, with a target size and overlap set in config. Store: chunk_id, url, title, heading_path, language, text, fetched_at, embedding, tsvector.
Create the tsvector with the language-appropriate Postgres config (finnish or english); pick the config from the source's language field.
Re-ingestion is idempotent (based on a content hash).
DoD: make ingest fills the DB; a CLI command python -m app.retrieval.debug "query" prints the top results from vector, keyword and hybrid search side by side.
Phase 5: Chat with citations
POST /chat takes: the current letter analysis (redacted text + structured fields), the chat history, the question, and the output language.
Retrieval: hybrid search over the knowledge base, plus the letter itself as source [L].
If no chunk passes the relevance threshold and the letter doesn't contain the answer, return refused: true with a helpful message (e.g. which agency to contact). This is decided in code, not left to the LLM alone.
The prompt requires citing [n] after each claim. citation_check.py verifies every marker maps to a provided source; answers with invalid citations get one regeneration, then are refused.
Add a stretch goal (after the DoD): stream responses over Server-Sent Events (SSE).
DoD: tests for the refusal path and citation validation (mocked LLM); a manual demo with 5 example questions.
Phase 6: Actions
POST /actions/ics: verified deadlines → .ics download (using the icalendar library), with a reminder 3 days before. The number of days is configurable.
POST /actions/reply-draft: a short, polite reply or next-step checklist in Finnish and the user's language, built from the analysis. Mark it clearly as a draft to review.
DoD: the generated .ics imports into Google Calendar or Apple Calendar (state which one you tested, or say you couldn't test it).
Phase 7: Frontend
Upload page: drag and drop; output-language selector (English, Finnish, Swedish, plus a few others); a privacy note saying what happens to the file; a loading state that shows the processing steps.
Results page:
Summary card at the top.
Deadlines (sorted, with days remaining), amounts, reference numbers, an action checklist.
Each item has a "show in letter" link that scrolls to and highlights the source quote in LetterTextViewer.
Unverified items are shown in a separate "Couldn't confirm" section.
Redacted placeholders are shown back to the user as their original values (from the in-request mapping returned to the client), with a small "hidden from AI" badge.
Buttons: download .ics, generate reply draft.
Chat panel: citation chips open the source (an external URL or the highlighted letter text); refused answers have a distinct style.
A disclaimer footer on every page: "Not legal advice. Always check with the agency."
Accessible (keyboard navigation, labels, contrast) and responsive.
All backend calls go through lib/api-client.ts using the generated types.
DoD: the full flow works end to end on a fictional letter; there are no TypeScript errors; lint passes.
Phase 8: Evaluation harness
Create at least 15 fictional letters covering different agencies and letter types (tax decision, payment reminder, residence permit request for more information, housing company notice, etc.). Use realistic Finnish, but fictional people and numbers. Each letter has a gold JSON file with the expected deadlines, amounts and actions.
Write 30+ Q&A eval questions with the expected source URL(s), including questions that should be refused.
run_eval.py reports:
extraction: precision and recall per field type, plus deadline date exact-match accuracy,
grounding rate: the share of LLM quotes that were verified,
retrieval: recall@5 and MRR for vector-only vs keyword-only vs hybrid,
chat: citation validity rate, correct-refusal rate, and faithfulness scored by an LLM judge (describe the judge prompt and its limits honestly),
latency (p50, p95) and token usage per request.
Write a markdown report into eval/reports/.
DoD: one full eval run is committed with its real numbers, whatever they are. Do not tune the numbers to look good, and do not fabricate results.
Phase 9: Hardening and presentation
Rate limiting on the upload and chat endpoints; tight CORS; upload size limits.
Structured logs with request ID, latency, tokens, and estimated cost (use price constants from config, with a comment saying they must be updated by hand).
README.md: the problem, a demo GIF placeholder, the architecture diagram (Mermaid), the design decisions, the eval results table, known limitations, and how to run it.
docs/ARCHITECTURE.md: short ADR-style entries for each major decision (why hybrid search, why local OCR, why redaction comes before the LLM, why plain Python instead of an agent framework).
docs/PRIVACY.md: a data-flow table (data, where it goes, how long it is kept).
Deployment notes for an EU-region host. Don't deploy anything without asking.
DoD: a fresh clone followed by docker compose up works with only .env filled in. Ask Talha to test this.
Optional Phase 10 (only if Talha asks): Vision mode
An opt-in mode that sends the page image to a vision-capable LLM for better layout understanding, with a clear warning that the image (including personal data) leaves the server. Compare its extraction accuracy with the OCR mode in the eval harness. 6. Things Talha must be able to explain (make sure the code and docs support this)
Why redaction happens before the LLM, and how the mapping is kept out of logs.
How grounding verification works, and what happens to unverified fields.
Why hybrid search plus RRF, and why Finnish needs stemming for keyword search.
How refusals are decided in code, not by the LLM's mood.
What the eval numbers mean, where the system fails, and what he would improve next.
Trade-offs: local OCR vs vision LLM; e5 vs BGE-M3; Postgres FTS vs a separate search engine.

Start by replying with your summary, the plan, and your questions. Do not write code yet.
