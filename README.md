# KnowledgeOS

A self-hosted research workspace. Drop papers, notes or documentation into a project, ask questions, and get answers built only from those files, with citations pointing at the passage each claim came from.

I built this to work through the parts of RAG that demos usually skip: real ingestion, hybrid retrieval, citation checking, stored evaluation numbers, and the operational pieces (queues, quotas, audit trail) that make it behave like a product instead of a notebook.

## What you can do with it

- **Ask a workspace.** Questions are answered from your documents only. If the sources don't cover it, you get "insufficient evidence" instead of a confident guess.
- **Follow up in chat.** Conversations keep a bounded recent window plus a rolling summary, so long threads stay coherent without sending the whole transcript to the model.
- **Turn a paper into study material.** One document becomes a cited summary with sections, key findings, a glossary, flashcards and a quiz.
- **Synthesize across documents.** Reports combine several sources into a structured comparison with per-claim citations.
- **Run a small research agent.** It plans a few searches, gathers evidence and writes one cited answer, capped at two model calls per run.
- **See how it is doing.** Each workspace has analytics (latency, tokens, failure reasons, feedback) and the owner gets an audit trail of changes.

## How a question gets answered

1. **Ingest** — a worker pulls text out of the file page by page, splits it into overlapping chunks and embeds them locally.
2. **Retrieve** — vector search and PostgreSQL full-text search run in parallel inside the workspace.
3. **Fuse** — reciprocal rank fusion merges the two rankings.
4. **Answer** — the model gets numbered passages and is told to use nothing else.
5. **Check** — citation markers that don't match a retrieved chunk are removed. If nothing valid is left, the answer becomes an honest refusal.
6. **Record** — status, tokens, latency and per-chunk metadata are stored so you can inspect or measure the run later.

Embeddings run on the machine. Only the handful of passages selected for one question are sent to the language model.

## Stack

| Layer | Choice |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind, TanStack Query |
| Backend | Django, Django REST Framework, service layer, thin views |
| Data | PostgreSQL 17 with pgvector, Redis |
| Jobs | Celery for ingestion, summaries, briefs, reports and agent runs |
| Embeddings | `BAAI/bge-small-en-v1.5` via fastembed, computed locally |
| Generation | Any OpenAI-compatible API; `.env.example` uses Groq's free tier |

## Getting started

You need Docker, Python 3.13 (installed by `uv` if missing), Node 20+, and `libmagic` (`sudo apt install libmagic1`). First ingestion downloads the embedding model once.

**1. Configure**

```bash
cp .env.example .env
# set SECRET_KEY and OPENAI_API_KEY
```

**2. Start the database and Redis**

```bash
docker compose up -d
```

This uses ports `5436` (Postgres) and `6382` (Redis) under the Compose project `knowledgeos`, so it won't collide with a local Postgres on 5432 or Redis on 6379.

**3. Backend and worker**

```bash
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py runserver 127.0.0.1:8000
```

In a second terminal:

```bash
cd backend
uv run celery -A config worker -l info
```

Uploads stay `queued` until this worker is running.

**4. Frontend**

```bash
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173, register, create a workspace and upload a PDF or Markdown file. When the document turns **Ready**, the Ask, Chat, Research, Agent and Analytics tabs are live.

API health: http://127.0.0.1:8000/api/v1/health/ · API docs: http://127.0.0.1:8000/api/docs/

## Checks

```bash
cd backend && uv run pytest                        # 125 tests
cd backend && uv run ruff check . && uv run ruff format --check .
cd backend && uv run python manage.py makemigrations --check --dry-run
cd frontend && npm run build                       # type check + production build
```

There is also an end-to-end HTTP script (`./scripts/smoke_test.sh`) that registers a user, uploads files, checks duplicates and permissions, and cleans up.

The LLM is stubbed in tests, so the suite runs offline and costs nothing.

## Evaluation

One stored run, `e2e734db-72ff-45ba-a362-af57a05ace42`, on four documents and eleven questions, top-5 retrieval:

| Retrieval mode | Precision@5 | Recall@5 | MRR | Hit rate |
|---|---:|---:|---:|---:|
| semantic | 0.170 | 1.000 | 0.894 | 1.000 |
| hybrid | 0.273 | 1.000 | 0.955 | 1.000 |
| keyword | 0.249 | 1.000 | 1.000 | 1.000 |

Answers: 11 of 11 answered, faithfulness 1.000, relevance 1.000, completeness 0.918, citation precision 0.970.

Be careful reading those numbers. It is a small regression set with clean documents and no unanswerable questions, so recall saturates and the judge scores are close to their ceiling. The judge is also the same family of model as the generator. Treat it as a smoke test that catches regressions, not as evidence that the system is good on messy real-world corpora.

Reproduce it with:

```bash
cd backend && uv run python manage.py evaluate_retrieval --top-k 5   # retrieval only
cd backend && uv run python manage.py evaluate_quality --answers --sleep 3
```

Free-tier rate limits can make the answer run take a few minutes; the client retries `429`s.

## Running it in production mode

```bash
cp .env.production.example .env.production
# replace SECRET_KEY, POSTGRES_PASSWORD and hostnames
docker compose -f docker-compose.prod.yml up -d --build
```

This is a separate Compose project (`knowledgeos-prod`). Postgres and Redis have no host ports, gunicorn serves Django behind WhiteNoise, a worker runs separately, and nginx serves the built SPA on http://127.0.0.1:8080 while proxying `/api`, `/admin` and `/static`.

TLS is not included. Put a reverse proxy with a certificate in front of 8080, set `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` to the real domain, and schedule backups with `./scripts/backup.sh`, which dumps Postgres and the media volume.

## What it doesn't do

- No OCR, so scanned PDFs won't work.
- No reranker yet; hybrid RRF is the baseline.
- No streaming; answers arrive when they're finished.
- One embedding model at a time. Switching models means a migration and re-embedding.
- Reports and study packs can't be regenerated in place. You create a new one.
- Workspace sharing is modeled in the backend, but the UI still treats a workspace as single-owner.
- No email verification, password reset, SSO or virus scanning.
- The Compose stack is production-like, not a managed deployment. Monitoring and backups are on you.

## Layout

```
backend/
  config/            settings split into base, dev, test and prod
  apps/
    accounts/        email-based auth, session + CSRF
    workspaces/      workspace and membership scoping
    documents/       upload, validation, storage, ingestion, chunks
    retrieval/       semantic, keyword and hybrid search
    rag/             answer generation and citation validation
    conversations/   bounded chat memory and summaries
    research/        study packs and multi-document reports
    evaluation/      dataset, metrics, judge, stored runs
    feedback/        per-user votes on answers
    agent/           bounded plan, search and report loop
    audit/           append-only workspace activity
    integrations/    embedding and LLM adapters
    common/          errors, pagination, analytics, health, throttles
  tests/
frontend/src/
  components/  context/  pages/  lib/
scripts/           smoke test and backup
```

## Configuration

Everything lives in `.env`, which is git-ignored. The values worth knowing:

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | local Postgres on `5436` | |
| `REDIS_URL` | local Redis on `6382` | Celery broker |
| `OPENAI_API_KEY` | empty | never commit it |
| `OPENAI_BASE_URL` | Groq in the example | any OpenAI-compatible endpoint |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | must match `EMBEDDING_DIMENSIONS` |
| `RAG_TOP_K` / `RAG_MIN_SIMILARITY` | `6` / `0.25` | retrieval breadth and cutoff |
| `THROTTLE_*` | e.g. `30/min` for ask | Redis-backed rate limits |
| `WORKSPACE_MAX_DOCUMENTS` / `_STORAGE_MB` | `500` / `5120` | `0` disables a limit |
| `AGENT_MAX_QUERIES` / `_EVIDENCE` | `4` / `10` | caps per agent run |

The full list with comments is in `.env.example`.

## How it was built

Five phases, each finished and tested before the next: foundation and document management, then retrieval and grounded answers, then conversations and research, then evaluation and observability, then hardening and deployment. Design notes, the schema, the API reference and the evaluation methodology are kept locally in `~/Documents/KnowledgeOS-docs`, outside the repository.
