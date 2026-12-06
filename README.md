# KnowledgeOS

**An AI-powered knowledge and research workspace.** Upload research papers, notes and documentation, organize them into isolated workspaces, and — from Phase 2 onward — ask questions that are answered from your sources with verifiable citations.

> **Current status: Phase 1 complete.** Workspaces, document upload/management, authentication and the full SaaS shell are working and tested. There is **no AI functionality yet** — no chat, no embeddings, no fake processing states. Phase 2 builds the ingestion and RAG pipeline on top of this foundation.

---

## What works today

| Area | Implemented |
|---|---|
| Authentication | Register, login, logout, profile update, session + CSRF |
| Workspaces | Create, list, rename, delete; owner/editor/viewer roles; membership-scoped access |
| Documents | PDF/TXT/MD upload, magic-byte validation, SHA-256 de-duplication, list/search/filter, authorized download, delete |
| Dashboard | Real counts, storage usage, recent documents, activity derived from actual rows |
| Frontend | Responsive React SaaS UI, light/dark themes, loading/empty/error states, drag-and-drop uploads with progress |
| Infrastructure | Isolated Docker Compose (PostgreSQL 17 + pgvector, Redis 7), Celery wired for Phase 2 |
| Quality | 35 backend tests, ruff lint/format, TypeScript build, end-to-end smoke script |

---

## Architecture at a glance

```
React SPA (Vite + TypeScript + Tailwind)
        │  /api/v1  — session cookie + CSRF, same origin via Vite proxy
        ▼
Django + DRF  ── thin views: validate → authorize → serialize
        ▼
services/     ── business logic (upload, create workspace, delete + file cleanup)
        ▼
selectors/    ── read queries with workspace scoping
        ▼
PostgreSQL 17 + pgvector        Local document storage (authorized downloads only)
```

Detailed design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · Schema: [docs/DATABASE.md](docs/DATABASE.md) · API: [docs/API.md](docs/API.md) · Decisions: [docs/DECISIONS.md](docs/DECISIONS.md) · Debugging: [docs/DEBUGGING.md](docs/DEBUGGING.md)

---

## Quick start

### Prerequisites

- Python **3.13** (installed automatically by `uv` if missing)
- Node.js 20+ and npm
- Docker + Docker Compose
- `libmagic` (`file` package) for MIME detection

### 1. Configure

```bash
cp .env.example .env
# edit SECRET_KEY for anything beyond local development
```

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

API: http://127.0.0.1:8000/api/v1/health/  
OpenAPI docs: http://127.0.0.1:8000/api/docs/  
Admin (after `createsuperuser`): http://127.0.0.1:8000/admin/

### 4. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://127.0.0.1:5173**, register an account, create a workspace, and upload a PDF or Markdown file.

---

## Verification

```bash
# Backend tests (35)
cd backend && uv run pytest

# Lint + format
cd backend && uv run ruff check . && uv run ruff format --check .

# Frontend type-check + production build
cd frontend && npm run build

# Full HTTP round-trip (requires both dev servers running)
./scripts/smoke_test.sh
```

The smoke test registers a user, creates a workspace, uploads two documents, verifies duplicate rejection (409), checks dashboard counts, downloads a file, deletes everything and logs out.

---

## Debugging

VS Code configurations are committed in `.vscode/`:

| Configuration | Use it for |
|---|---|
| **Django: runserver (debug)** | Breakpoints in views, services, selectors and models |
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
│   │   ├── documents/          # upload, validation, storage, lifecycle
│   │   └── common/             # errors, pagination, dashboard, health
│   └── tests/                  # pytest suites
├── frontend/src/
│   ├── components/             # ui primitives + domain components
│   ├── context/                # auth, theme, toasts
│   ├── pages/                  # dashboard, workspaces, settings, auth
│   └── lib/                    # API client, query client, utilities
├── docs/                       # architecture, schema, API, decisions, debugging, phase log
├── scripts/smoke_test.sh
├── .vscode/                    # launch, tasks, settings, extension recommendations
└── docker-compose.yml
```

---

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | dev placeholder | Django signing key |
| `DEBUG` | `true` | Debug mode |
| `DATABASE_URL` | `postgres://knowledgeos:…@127.0.0.1:5436/knowledgeos` | PostgreSQL DSN |
| `REDIS_URL` | `redis://127.0.0.1:6382/0` | Celery broker (Phase 2) |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Host allowlist |
| `CSRF_TRUSTED_ORIGINS` | dev origins | SPA origins allowed to POST |
| `MAX_UPLOAD_SIZE_MB` | `25` | Upload limit |
| `OPENAI_API_KEY` | empty | Required from Phase 2 |

Secrets live only in `.env` (git-ignored). `.env.example` contains names, never values.

---

## Known limitations (Phase 1)

- No AI: extraction, chunking, embeddings, retrieval, chat and citations arrive in Phase 2.
- Document search matches **filenames**, not content (content search needs extracted text).
- No email verification, password reset or social login.
- No rate limiting, object-storage backend or production deployment yet (Phase 5).
- Workspaces are single-owner in the UI; the membership model and viewer/editor permissions already exist.
- Celery and Redis are wired but no tasks are registered yet.

---

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Foundation, auth, workspaces, document management, SaaS UI | ✅ Complete |
| 2 | Ingestion, chunking, embeddings, pgvector, hybrid search, grounded RAG + citations | Next |
| 3 | Multi-document research, summaries, reports, conversations, study tools | Planned |
| 4 | Evaluation (Ragas + manual), observability, feedback, experiments | Planned |
| 5 | Hardening, rate limits, prompt-injection defenses, deployment, research agent | Planned |

See [docs/ROADMAP.md](docs/ROADMAP.md) for phase gates and deliverables.
