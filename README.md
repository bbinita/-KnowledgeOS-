# KnowledgeOS

**An AI-powered knowledge and research workspace.** Upload research papers, notes and documentation, organize them into isolated workspaces, and ask questions answered from your own sources with citations to the exact passages used.

> **Current status: Phase 5 complete.** Authentication, workspaces, document management, asynchronous ingestion, local embeddings, pgvector retrieval, grounded RAG, conversations, study packs, research reports, stored evaluation, feedback, analytics, audit logging and a bounded research agent are implemented and tested. A production-like Docker stack and CI workflow are included. The UI labels the phase honestly; there is no fake AI path.

---

## What works today

| Area | Implemented |
|---|---|
| Authentication | Register, login, logout, profile update, session + CSRF |
| Workspaces | Create, list, rename, delete; owner/editor/viewer roles; membership-scoped access |
| Documents | PDF/TXT/MD upload, magic-byte validation, SHA-256 de-duplication, list/search/filter, authorized download, delete |
| Ingestion | Celery pipeline, PyMuPDF page-aware extraction, configurable chunking, local embeddings, per-stage status |
| Retrieval | pgvector cosine search, PostgreSQL full-text search, reciprocal rank fusion, workspace/document filters |
| RAG | Grounded answers, strict citation validation, insufficient-evidence path, token/latency usage records |
| Conversations | Private multi-turn chats, bounded recent window + rolling summary, follow-up query rewriting, rename/delete |
| Study packs | Async cited summary, sections, key findings, glossary, flashcards and interactive quiz per document |
| Reports | Async multi-document synthesis with seven sections, comparison guidance and validated citations |
| Feedback | Helpful / not helpful with reason and comment on Ask results and assistant messages; one vote per user/target |
| Evaluation | Hand-checked dataset, stored retrieval and answer runs, staff-only quality page, no hand-typed metrics |
| Observability | 7/30/90-day workspace analytics: outcomes, p50/p95 latency, tokens, feedback, storage, generation failures |
| Research agent | Fixed plan → search → collect → report loop, at most two provider calls, cited answer and stored trace |
| Audit | Owner-only append-only trail of workspace mutations; identifiers and actions, never content |
| Hardening | Redis-backed rate limits, per-workspace quotas, secure production settings, health probes |
| Deployment | Dockerfiles, nginx SPA proxy, isolated production Compose stack, CI workflow, backup script |
| Frontend | Responsive SaaS UI, light/dark themes, chat with per-message sources, agent, analytics, audit, quality pages |
| Quality | 125 backend tests, ruff lint/format, TypeScript build, stored evaluation run, end-to-end smoke script |

---

## Architecture at a glance

```
React SPA (Vite + TypeScript + Tailwind)
        │  /api/v1  — session cookie + CSRF, same origin via Vite proxy
        ▼
Django + DRF  ── thin views: validate → authorize → serialize
        ▼
services/     ── upload, workspace lifecycle, RAG orchestration
        ├── documents/ingestion/ ── extract → chunk → embed
        ├── retrieval/           ── semantic + keyword + RRF
        ├── rag/                 ── context → prompt → validate → persist
        ├── conversations/       ── bounded memory → rewrite → turn
        ├── research/            ── map-reduce briefs and reports
        ├── agent/               ── fixed plan → search → collect → report
        ├── evaluation/          ── stored retrieval and answer measurements
        └── audit/               ── append-only workspace mutation trail
        ▼
PostgreSQL 17 + pgvector        Local document storage (authorized downloads only)
        ▲
Celery worker ── Redis broker ── ingestion, summaries, briefs, reports, agent runs
```

Detailed design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · Schema: [docs/DATABASE.md](docs/DATABASE.md) · API: [docs/API.md](docs/API.md) · RAG explained: [docs/RAG.md](docs/RAG.md) · Research pipelines: [docs/RESEARCH.md](docs/RESEARCH.md) · Evaluation: [docs/PHASE-4.md](docs/PHASE-4.md) · Hardening and deployment: [docs/PHASE-5.md](docs/PHASE-5.md) · Decisions: [docs/DECISIONS.md](docs/DECISIONS.md) · Debugging: [docs/DEBUGGING.md](docs/DEBUGGING.md)

---

## Quick start

### Prerequisites

- Python **3.13** (installed automatically by `uv` if missing)
- Node.js 20+ and npm
- Docker + Docker Compose
- `libmagic` (`file` package) for MIME detection
- Network access on first ingestion (the embedding model is downloaded once)

### 1. Configure

```bash
cp .env.example .env
# edit SECRET_KEY
# set OPENAI_API_KEY (Groq, OpenAI, Gemini or a local Ollama endpoint)
```

The default `.env.example` points generation at Groq's OpenAI-compatible endpoint. Embeddings run locally; no document text is sent anywhere for indexing.

### 2. Start infrastructure

```bash
docker compose up -d
```

This creates an **isolated** stack named `knowledgeos`:

| Service | Host port | Notes |
|---|---|---|
| PostgreSQL 17 + pgvector | `127.0.0.1:5436` | Existing 5432–5435 untouched |
| Redis 7 | `127.0.0.1:6382` | Existing 6379–6381 untouched |

Volumes: `knowledgeos_pgdata`, `knowledgeos_redisdata`. Nothing else on your machine is modified.

### 3. Backend

```bash
cd backend
uv sync                       # creates .venv with Python 3.13
uv run python manage.py migrate
uv run python manage.py runserver 127.0.0.1:8000
```

In a second terminal, start the background worker (ingestion, conversation summaries and research generation):

```bash
cd backend
uv run celery -A config worker -l info
```

Without the worker, uploads stay `queued` and no content is indexed.

API: http://127.0.0.1:8000/api/v1/health/  
OpenAPI docs: http://127.0.0.1:8000/api/docs/  
Admin (after `createsuperuser`): http://127.0.0.1:8000/admin/

### 4. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://127.0.0.1:5173**, register an account, create a workspace, upload a PDF or Markdown file, wait for **Ready**, then use **Ask**. The workspace also exposes **Agent**, **Analytics** and, for the owner, **Audit**. Staff users see a global **Quality** page.

### 5. Production-like stack (optional)

```bash
cp .env.production.example .env.production
# replace SECRET_KEY, POSTGRES_PASSWORD and hostnames
docker compose -f docker-compose.prod.yml up -d --build
```

This is a separate Compose project (`knowledgeos-prod`) with private PostgreSQL/Redis, gunicorn + WhiteNoise, a Celery worker, and nginx on **http://127.0.0.1:8080**. TLS is expected in front of it. Deployment details, backups and CI are in [docs/PHASE-5.md](docs/PHASE-5.md).

---

## How a question is answered

1. **Ingest** — the worker extracts text page by page, splits it into overlapping page-aware chunks, embeds each chunk locally and stores the vectors in pgvector.
2. **Retrieve** — your question is embedded with the same model. Vector search and PostgreSQL full-text search run in parallel inside the workspace; only `ready` documents are visible.
3. **Fuse** — reciprocal rank fusion combines the two rankings without comparing incompatible scores.
4. **Generate** — the model receives numbered passages and a system prompt that forbids outside knowledge and invented citations.
5. **Validate** — citation markers that do not map to a retrieved chunk are removed. If nothing valid remains, the answer becomes "insufficient evidence" rather than an uncited claim.
6. **Record** — question, answer, status, model, token usage, latency and per-chunk retrieval metadata are persisted for feedback, analytics and evaluation.

Full explanation: [docs/RAG.md](docs/RAG.md).

## How a chat follow-up works

1. The conversation service builds a context from the rolling summary plus the most recent turns, capped by message count and characters.
2. The follow-up is rewritten into a standalone retrieval query. If the rewrite fails, the original question is used.
3. Retrieval, generation and citation validation run exactly as for a one-off question, with the conversation context marked as non-evidence.
4. Older turns are folded into the summary asynchronously once the thread outgrows the recent window.
5. Briefs and reports use the same marker validator but a bounded map-reduce pipeline for long or multiple documents.

Full explanation: [docs/RESEARCH.md](docs/RESEARCH.md).

## How the research agent works

1. One provider call plans a small set of search queries, capped by `AGENT_MAX_QUERIES`.
2. The server executes hybrid retrieval for each query inside the workspace.
3. Evidence is deduplicated and capped by `AGENT_MAX_EVIDENCE`.
4. One synthesis call writes the answer from those passages; citations are validated against the evidence actually sent.
5. If planning fails, the original question becomes the single query. If no supported citation survives, the run ends as `insufficient_evidence` instead of returning uncited prose.

A run therefore makes at most two provider calls, and every intermediate step is stored for review.

Full explanation: [docs/PHASE-5.md](docs/PHASE-5.md).

---

## Evaluation snapshot

Stored run `e2e734db-72ff-45ba-a362-af57a05ace42` (11 questions, 4 documents, top-5, local `bge-small-en-v1.5`, Groq `qwen/qwen3.8-27b`):

| Mode | Precision@5 | Recall@5 | MRR | Hit rate |
|---|---:|---:|---:|---:|
| semantic | 0.170 | 1.000 | 0.894 | 1.000 |
| hybrid | 0.273 | 1.000 | 0.955 | 1.000 |
| keyword | 0.249 | 1.000 | 1.000 | 1.000 |

Answer pass: 11/11 answered, 0 failed, faithfulness 1.000, relevance 1.000, completeness 0.918, citation support 1.000, citation precision 0.970.

This is a **regression smoke set**, not a benchmark: four clean documents, eleven easy questions, no unanswerable cases. The judge shares the generator's provider. Full methodology and limitations: [docs/PHASE-4.md](docs/PHASE-4.md).

---

## Verification

```bash
# Backend tests (125)
cd backend && uv run pytest

# Lint + format + migration check
cd backend && uv run ruff check . && uv run ruff format --check .
cd backend && uv run python manage.py makemigrations --check --dry-run

# Frontend type-check + production build
cd frontend && npm run build

# Retrieval metrics only, no provider calls
cd backend && uv run python manage.py evaluate_retrieval --top-k 5

# Stored retrieval + answers + judge (provider calls)
cd backend && uv run python manage.py evaluate_quality --answers --sleep 3 --top-k 5

# Full HTTP round-trip (requires Django + Vite running)
./scripts/smoke_test.sh
```

The smoke test registers a user, creates a workspace, uploads two documents, verifies duplicate rejection (409), checks dashboard counts, downloads a file, deletes everything and logs out.

Both evaluation commands seed a temporary workspace with real embeddings and delete it afterwards; the measurement row remains. A free-tier provider can return `429`; the client retries, so a full answer run can take several minutes.

---

## Debugging

VS Code configurations are committed in `.vscode/`:

| Configuration | Use it for |
|---|---|
| **Django: runserver (debug)** | Breakpoints in views, services, selectors, ingestion and RAG |
| **Django: debug current test file** | Stepping through a test and the code it calls |
| **Django: debug all tests** | The full suite under the debugger |
| **Frontend: Chrome (Vite)** | Breakpoints in React/TypeScript source |
| **Full stack: Django + Chrome** | Both at once (start Vite first) |

Open **Run and Debug** (`Ctrl+Shift+D`), choose a configuration and press **F5**. The debug server uses `--noreload` so breakpoints are actually hit; stop any terminal `runserver` first.

Full walkthrough, breakpoint recipes and troubleshooting: [docs/DEBUGGING.md](docs/DEBUGGING.md).

---

## Project structure

```
knowledge/
├── backend/
│   ├── config/                 # settings split: base / dev / test / prod
│   ├── apps/
│   │   ├── accounts/           # custom email user, session auth
│   │   ├── workspaces/         # workspace + membership + scoping
│   │   ├── documents/          # upload, validation, storage, ingestion, chunks
│   │   ├── retrieval/          # semantic, keyword and hybrid search + evaluation
│   │   ├── rag/                # grounded answers, citation validation, query history
│   │   ├── conversations/      # private chats, bounded context, rolling summaries
│   │   ├── research/           # cited study packs and multi-document reports
│   │   ├── evaluation/         # dataset, metrics, judge, stored runs, commands
│   │   ├── feedback/           # per-user answer feedback and upsert services
│   │   ├── agent/              # bounded plan/search/collect/report runs
│   │   ├── audit/              # append-only workspace audit trail
│   │   ├── integrations/       # embedding and LLM provider adapters
│   │   └── common/             # errors, pagination, dashboard, analytics, health, throttles
│   └── tests/                  # pytest suites
├── frontend/src/
│   ├── components/             # ui primitives + citation/feedback/research components
│   ├── context/                # auth, theme, toasts
│   ├── pages/                  # dashboard, workspaces, ask, chat, agent, analytics, audit, quality, research, settings, auth
│   └── lib/                    # API client, query client, utilities
├── docs/                       # architecture, schema, API, RAG, research, decisions, phase logs
├── docs/evaluation/            # hand-checked retrieval dataset
├── scripts/smoke_test.sh       # end-to-end HTTP flow
├── scripts/backup.sh           # PostgreSQL + media backup
├── .github/workflows/ci.yml    # backend tests/lint + frontend build
├── .vscode/                    # launch, tasks, settings, extension recommendations
├── docker-compose.yml          # development infrastructure
└── docker-compose.prod.yml     # production-like application stack
```

---

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | dev placeholder | Django signing key |
| `DEBUG` | `true` | Debug mode |
| `DATABASE_URL` | `postgres://knowledgeos:…@127.0.0.1:5436/knowledgeos` | PostgreSQL DSN |
| `REDIS_URL` | `redis://127.0.0.1:6382/0` | Celery broker |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Host allowlist |
| `CSRF_TRUSTED_ORIGINS` | dev origins | SPA origins allowed to POST |
| `MAX_UPLOAD_SIZE_MB` | `25` | Upload limit |
| `INGEST_ON_UPLOAD` | `true` | Queue ingestion after upload |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Local embedding model |
| `EMBEDDING_DIMENSIONS` | `384` | Must match the database column |
| `OPENAI_API_KEY` | empty | Provider key (never commit) |
| `OPENAI_BASE_URL` | Groq in `.env.example` | Any OpenAI-compatible endpoint |
| `OPENAI_CHAT_MODEL` | `qwen/qwen3.8-27b` in example | Chat model |
| `CHUNK_SIZE_CHARS` | `1400` | Chunking strategy |
| `CHUNK_OVERLAP_CHARS` | `200` | Overlap between chunks |
| `RAG_TOP_K` | `6` | Passages sent to the model |
| `RAG_MIN_SIMILARITY` | `0.25` | Vector relevance threshold |
| `CONVERSATION_CONTEXT_MESSAGES` | `8` | Recent turns included in chat context |
| `CONVERSATION_CONTEXT_CHARS` | `4000` | Chat context character budget |
| `RESEARCH_BATCH_CHARS` | `6000` | Map-reduce batch size |
| `RESEARCH_MAX_BATCHES_PER_DOCUMENT` | `8` | Map call cap per document |
| `CACHE_URL` | Redis db 1 | DRF throttle counters and health probe |
| `THROTTLE_AUTH` / `ASK` / `UPLOAD` / `RESEARCH` / `FEEDBACK` | `10/min`, `30/min`, `60/hour`, `20/hour`, `60/hour` | Endpoint rate limits |
| `WORKSPACE_MAX_DOCUMENTS` | `500` | Per-workspace upload count; `0` disables |
| `WORKSPACE_MAX_STORAGE_MB` | `5120` | Per-workspace storage; `0` disables |
| `AGENT_MAX_QUERIES` | `4` | Hard cap on agent searches per run |
| `AGENT_MAX_EVIDENCE` | `10` | Hard cap on collected passages |
| `AGENT_MAX_OUTPUT_TOKENS` | `800` | Agent synthesis output cap |

The full list, with comments, is in `.env.example`. Secrets live only in `.env` (git-ignored).

---

## Known limitations

- No OCR for scanned/image-only PDFs.
- No reranker; hybrid RRF is the measured baseline.
- No streaming responses; Ask, chat and the agent wait for the full answer.
- One embedding model at a time; changing it requires a migration and re-embedding.
- Evaluation is a small smoke set (4 documents, 11 questions) with saturated judge scores, not a production benchmark.
- Conversation summaries are compressed and best-effort; a transient provider failure can lose nuance until the next successful summary.
- Long documents are sampled across at most 8 map batches, so localized details can be missed.
- Reports cannot be regenerated in place; create a new report to replace one.
- Feedback comments are private review input; there is no moderation workflow.
- No hosted URL, TLS certificate, email verification, password reset, virus scanning or SSO yet.
- Workspaces are single-owner in the UI; the membership model and viewer/editor permissions already exist.
- Normal ingestion, research generation and agent runs require a running Celery worker; a broker failure is reported on the row.
- The production-like Compose stack is not a managed deployment; backups and monitoring must be scheduled by the operator.

---

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Foundation, auth, workspaces, document management, SaaS UI | ✅ Complete |
| 2 | Ingestion, chunking, embeddings, pgvector, hybrid search, grounded RAG + citations | ✅ Complete |
| 3 | Multi-document research, summaries, reports, conversations, study tools | ✅ Complete |
| 4 | Evaluation, stored runs, observability, feedback | ✅ Complete |
| 5 | Hardening, audit, quotas, bounded agent, deployment, CI | ✅ Complete |

See [docs/ROADMAP.md](docs/ROADMAP.md) for phase gates and deliverables.
