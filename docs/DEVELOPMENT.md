# Development guide

## Toolchain

| Tool | Version | Notes |
|---|---|---|
| Python | 3.13 | Managed by `uv`; 3.14 breaks several ML wheels |
| Django | 5.2 LTS | |
| debugpy | 1.8 | Dev dependency; drives VS Code breakpoints |
| PostgreSQL | 17 + pgvector | Docker |
| Redis | 7 | Docker |
| Node.js | 20+ (22 used) | |
| uv | 0.13+ | Python env + dependency management |

## First-time setup

```bash
git clone <repo> knowledge && cd knowledge
cp .env.example .env
# set SECRET_KEY and OPENAI_API_KEY for anything beyond local development

docker compose up -d

cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py createsuperuser   # email + password
uv run python manage.py runserver 127.0.0.1:8000
```

In a second terminal, start the background worker (ingestion, conversation summaries and research generation):

```bash
cd backend
uv run celery -A config worker -l info
```

In a third terminal:

```bash
cd frontend
npm install
npm run dev
```

The first ingestion downloads the embedding model into `.cache/fastembed` (git-ignored). It needs network access; later runs are offline.

- App: http://127.0.0.1:5173
- API health: http://127.0.0.1:8000/api/v1/health/
- OpenAPI: http://127.0.0.1:8000/api/docs/
- Admin: http://127.0.0.1:8000/admin/

## Ports and isolation

| Port | Owner | Notes |
|---|---|---|
| 5173 | Vite dev server | SPA |
| 8000 | Django | API |
| 5436 | `knowledgeos-db` | PostgreSQL + pgvector |
| 6382 | `knowledgeos-redis` | Redis |

Ports 5432–5435 and 6379–6381 are used by other local projects and are **not** touched. Compose project name `knowledgeos` prefixes every container, network and volume.

Check for conflicts before starting:

```bash
ss -ltnp | grep -E ':(5173|8000|5436|6382)'
docker ps --format '{{.Names}}\t{{.Ports}}'
```

## Environment variables

Loaded from the repository-root `.env` by `django-environ`.

| Variable | Required | Default | Notes |
|---|---|---|---|
| `SECRET_KEY` | prod | dev placeholder | |
| `DEBUG` | no | `true` | |
| `DATABASE_URL` | no | `postgres://knowledgeos:…@127.0.0.1:5436/knowledgeos` | |
| `REDIS_URL` | no | `redis://127.0.0.1:6382/0` | Celery broker |
| `ALLOWED_HOSTS` | prod | `localhost,127.0.0.1` | comma-separated |
| `CSRF_TRUSTED_ORIGINS` | prod | dev origins | comma-separated |
| `MAX_UPLOAD_SIZE_MB` | no | `25` | |
| `INGEST_ON_UPLOAD` | no | `true` | queue ingestion after upload |
| `EMBEDDING_PROVIDER` | no | `…fastembed_provider.FastEmbedProvider` | import path |
| `EMBEDDING_MODEL` | no | `BAAI/bge-small-en-v1.5` | must match `EMBEDDING_DIMENSIONS` |
| `EMBEDDING_DIMENSIONS` | no | `384` | schema dimension |
| `EMBEDDING_BATCH_SIZE` | no | `32` | |
| `EMBEDDING_CACHE_DIR` | no | `.cache/fastembed` | model download cache |
| `OPENAI_API_KEY` | yes | empty | never commit |
| `OPENAI_BASE_URL` | no | empty (OpenAI) | Groq/Gemini/Ollama compatible |
| `OPENAI_CHAT_MODEL` | no | `gpt-4.1-mini` | `.env.example` uses a Groq model |
| `OPENAI_TIMEOUT_SECONDS` | no | `60` | |
| `CHUNK_SIZE_CHARS` | no | `1400` | |
| `CHUNK_OVERLAP_CHARS` | no | `200` | |
| `CHUNK_MIN_CHARS` | no | `120` | short tail absorbed |
| `CHUNK_RESPECT_PAGE_BOUNDARIES` | no | `true` | |
| `RAG_TOP_K` | no | `6` | passages sent |
| `RAG_CANDIDATE_K` | no | `30` | per-retriever candidates |
| `RAG_MIN_SIMILARITY` | no | `0.25` | vector threshold |
| `RAG_RRF_K` | no | `60` | RRF smoothing |
| `RAG_MAX_CONTEXT_CHARS` | no | `9000` | context budget |
| `RAG_TEMPERATURE` | no | `0.1` | |
| `RAG_MAX_OUTPUT_TOKENS` | no | `700` | |
| `CONVERSATION_CONTEXT_MESSAGES` | no | `8` | recent turns sent to the model |
| `CONVERSATION_CONTEXT_CHARS` | no | `4000` | total chat context budget |
| `CONVERSATION_MESSAGE_CHARS` | no | `1200` | per-message cap in context |
| `CONVERSATION_SUMMARY_TRIGGER_EXTRA` | no | `4` | buffer before summarizing |
| `CONVERSATION_SUMMARY_BATCH_MESSAGES` | no | `20` | messages per summary call |
| `CONVERSATION_SUMMARY_MAX_CHARS` | no | `6000` | summary input cap |
| `RESEARCH_BATCH_CHARS` | no | `6000` | map-reduce batch budget |
| `RESEARCH_MAX_BATCHES_PER_DOCUMENT` | no | `8` | map calls per document |
| `RESEARCH_MAX_EVIDENCE` | no | `24` | global evidence markers |
| `RESEARCH_STUDY_CHARS` | no | `8000` | evidence budget for cards/quiz |
| `RESEARCH_MAX_OUTPUT_TOKENS` | no | `1400` | per research call |
| `RESEARCH_TEMPERATURE` | no | `0.1` | research calls |
| `CACHE_URL` | no | Redis db 1 | throttle counters + health probe |
| `THROTTLE_AUTH` | no | `10/min` | login/register |
| `THROTTLE_ASK` | no | `30/min` | ask + chat |
| `THROTTLE_UPLOAD` | no | `60/hour` | uploads |
| `THROTTLE_RESEARCH` | no | `20/hour` | briefs, reports, agent |
| `THROTTLE_FEEDBACK` | no | `60/hour` | feedback writes |
| `WORKSPACE_MAX_DOCUMENTS` | no | `500` | `0` disables |
| `WORKSPACE_MAX_STORAGE_MB` | no | `5120` | `0` disables |
| `AGENT_MAX_QUERIES` | no | `4` | hard cap per agent run |
| `AGENT_MAX_EVIDENCE` | no | `10` | collected passages |
| `AGENT_MAX_OUTPUT_TOKENS` | no | `800` | agent synthesis |

Settings module is selected by `DJANGO_SETTINGS_MODULE` (`config.settings.dev` by default). Tests use `config.settings.test` automatically via `pyproject.toml`; tests override embeddings with the deterministic provider and disable ingest-on-upload so they never download a model or need a broker.

## Daily commands

```bash
make up            # docker compose up -d
make backend       # Django dev server
make worker        # Celery worker (ingestion, summaries, research)
make frontend      # Vite dev server
make migrate       # apply migrations
make test          # pytest (125 tests)
make lint          # ruff check + format check
make format        # ruff autofix + format
make build         # TypeScript + production build
make smoke         # full HTTP smoke test (servers must be running)
make evaluate      # retrieval Recall/MRR on the hand-checked dataset
make evaluate-quality # stored retrieval + answer evaluation (provider calls)
make reingest      # re-queue ready documents after chunking/embedding changes
make prod-up       # production-like stack on 127.0.0.1:8080
make backup        # PostgreSQL + media backup into ./backups
make down          # stop infrastructure
```

Without `make`:

```bash
cd backend
uv run python manage.py makemigrations
uv run python manage.py migrate
uv run pytest
uv run ruff check . && uv run ruff format .

# Background worker: ingestion, conversation summaries, briefs and reports
uv run celery -A config worker -l info

# Re-process after changing chunking or the embedding model
uv run python manage.py reingest_documents --include-ready --sync

# Retrieval quality on the hand-checked dataset (temporary workspace)
uv run python manage.py evaluate_retrieval --top-k 5

# Stored retrieval + answer quality (provider calls; free tier may rate-limit)
uv run python manage.py evaluate_quality --answers --sleep 3 --top-k 5
```

## Adding a migration

1. Change the model.
2. `uv run python manage.py makemigrations <app>`
3. Review the generated file (never commit an unreviewed migration).
4. `uv run python manage.py migrate`
5. Run tests against a fresh test database.

Migrations are excluded from ruff line-length checks because Django generates long `AlterField` calls.

## Testing approach

- `tests/conftest.py` provides users, authenticated clients, workspaces, sample files and a `document_factory` that uploads real text and runs the real ingestion pipeline.
- `force_authenticate` keeps API tests fast; `test_session_auth_enforces_csrf_for_writes` uses a real session and `enforce_csrf_checks=True` to verify the browser contract.
- Test media goes to a throwaway directory created by `config/settings/test.py`.
- The test embedding provider is deterministic and offline. Tests assert plumbing, isolation, ranking behavior and citation validation — not semantic quality.
- **LLM tests use a stub provider** (`StubChatProvider` / `ResearchProvider`) so provider cost/availability never affects CI. Manual live-Groq runs are documented in [PHASE-2.md](PHASE-2.md) and [PHASE-3.md](PHASE-3.md).
- Security tests are first-class: cross-user 404s, viewer restrictions, invalid uploads, duplicate handling, file cleanup, cross-workspace retrieval, private query history, private conversations, viewer-only research reads.

Test suites:

| File | Area |
|---|---|
| `test_auth.py`, `test_workspaces.py`, `test_documents.py` | Phase 1 contract |
| `test_extraction.py` | real PDF creation + text extraction edge cases |
| `test_chunking.py` | offsets, overlap, boundaries, configuration |
| `test_ingestion.py` | pipeline success/failure/idempotency/Celery |
| `test_retrieval.py` | semantic, keyword, hybrid, isolation, filters |
| `test_rag.py` | citations, insufficient evidence, provider errors, history privacy |
| `test_conversations.py` | bounded context, follow-up rewrite, rolling summary, privacy, failed turns |
| `test_research.py` | map-reduce batching, citation rejection, briefs, multi-document reports, permissions |
| `test_feedback.py` | upsert, one target, own-target-only, audit, `my_feedback` |
| `test_analytics.py` | window math, outcome/latency/token/feedback aggregates, empty windows |
| `test_evaluation.py` | dataset validation, metrics, judge parsing, stored runs, staff-only API |
| `test_audit.py` | owner-only reads, snapshots, content-free metadata, workspace deletion |
| `test_quotas.py` | document and storage limits, `0` disables, no orphan files |
| `test_agent.py` | bounded plan/search/evidence, fallback, citation validation, permissions |

Run a single test:

```bash
uv run pytest tests/test_documents.py::test_duplicate_content_in_same_workspace_conflicts -vv
```

## Smoke test

With Django and Vite running:

```bash
./scripts/smoke_test.sh
```

It registers a throwaway account, creates a workspace, uploads two files, asserts duplicate rejection and dashboard counts, downloads a file, deletes everything, logs out, and removes the test account via the Django shell.

## Debugging

VS Code launch configurations live in `.vscode/` and are committed:

- **Django: runserver (debug)** — `manage.py runserver --noreload` under debugpy.
- **Django: debug current test file / all tests** — pytest with `-vv -s`.
- **Django: management command** — prompts for a `manage.py` argument.
- **Frontend: Chrome (Vite)** — breakpoints in `.tsx` sources via Vite source maps.
- **Full stack: Django + Chrome** — both together; start Vite first.
- **Attach: debugpy (port 5678)** — for Celery and standalone scripts.

Open **Run and Debug** (`Ctrl+Shift+D`) and press F5. Stop any terminal `runserver` first so port 8000 is free. `--noreload` matters: Django's autoreloader forks a child process the debugger cannot follow.

Tests under the debugger are a good way to learn a layer: open a file in `tests/`, set a breakpoint in the service it calls, and choose **Django: debug current test file**.

Full walkthrough, breakpoint recipes and troubleshooting: [DEBUGGING.md](DEBUGGING.md).

## Troubleshooting

**`connection refused` on 5436** — `docker compose ps`; start with `docker compose up -d`; check logs with `docker compose logs db`.

**`password authentication failed`** — `.env` must match the Compose credentials (`POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL`).

**403 on POST from the SPA** — CSRF. Confirm `/api/v1/auth/csrf/` returns a cookie and the request sends `X-CSRFToken`. In dev, use the Vite proxy (5173), not the Django origin directly from a different origin.

**`libmagic` missing** — install the `file` package (`sudo apt install libmagic1`); `python-magic` needs it for MIME sniffing.

**Port already in use** — check `ss -ltnp`. Do not stop other projects; change the KnowledgeOS port in `docker-compose.yml`, `.env`, and `vite.config.ts` together.

**Upload rejected as "not a valid PDF"** — the file must start with `%PDF-`. Renamed files are intentionally rejected.

**Document stuck in `queued`** — no Celery worker is running, or the worker is pointed at a different Redis database. Start `uv run celery -A config worker -l info` and check the broker URL.

**Document failed with a model/download error** — the first ingestion needs network access to download `BAAI/bge-small-en-v1.5` into `.cache/fastembed`. Pre-download by running an ingestion once with network access, or set `EMBEDDING_CACHE_DIR` to a shared cache.

**`vector(384)` / dimension errors** — `EMBEDDING_DIMENSIONS` must match the model and the database column. Changing either requires a migration and re-embedding; run `reingest_documents --include-ready --sync` afterwards.

**Ask returns 503 `llm_not_configured`** — `.env` has no `OPENAI_API_KEY`, or the settings process was started before the file was edited. Restart Django.

**Every answer is "insufficient evidence"** — check that documents are `ready`, that `RAG_MIN_SIMILARITY` is not too high for the embedding model, and that the question is answerable from the uploaded text. Use `retrieval_mode: "keyword"` to isolate retrieval from generation.

**Reset all dev data** — `docker compose down -v && docker compose up -d`, then migrate. This deletes only KnowledgeOS volumes. The model cache in `.cache/` is separate and survives.

## Code style

- Ruff with `E,F,I,B,UP,DJ` at 100 columns.
- Type hints on service/selector signatures and model methods.
- Docstrings explain *why*, not *what*.
- No business logic in views; no HTTP concepts in services.
- Keep provider-specific code behind adapters.
