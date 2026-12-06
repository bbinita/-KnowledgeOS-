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
# set SECRET_KEY for anything shared

docker compose up -d

cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py createsuperuser   # email + password
uv run python manage.py runserver 127.0.0.1:8000
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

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
| `OPENAI_API_KEY` | Phase 2 | empty | never commit |
| `OPENAI_CHAT_MODEL` | no | `gpt-4.1-mini` | |

Settings module is selected by `DJANGO_SETTINGS_MODULE` (`config.settings.dev` by default). Tests use `config.settings.test` automatically via `pyproject.toml`.

## Daily commands

```bash
make up            # docker compose up -d
make backend       # Django dev server
make frontend      # Vite dev server
make migrate       # apply migrations
make test          # pytest (35 tests)
make lint          # ruff check + format check
make format        # ruff autofix + format
make build         # TypeScript + production build
make smoke         # full HTTP smoke test (servers must be running)
make down          # stop infrastructure
```

Without `make`:

```bash
cd backend
uv run python manage.py makemigrations
uv run python manage.py migrate
uv run pytest
uv run ruff check . && uv run ruff format .
```

## Adding a migration

1. Change the model.
2. `uv run python manage.py makemigrations <app>`
3. Review the generated file (never commit an unreviewed migration).
4. `uv run python manage.py migrate`
5. Run tests against a fresh test database.

Migrations are excluded from ruff line-length checks because Django generates long `AlterField` calls.

## Testing approach

- `tests/conftest.py` provides users, authenticated clients, workspaces and sample files.
- `force_authenticate` keeps API tests fast; `test_session_auth_enforces_csrf_for_writes` uses a real session and `enforce_csrf_checks=True` to verify the browser contract.
- Test media goes to a throwaway directory created by `config/settings/test.py`.
- Security tests are first-class: cross-user 404s, viewer restrictions, invalid uploads, duplicate handling, file cleanup.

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

**Reset all dev data** — `docker compose down -v && docker compose up -d`, then migrate. This deletes only KnowledgeOS volumes.

## Code style

- Ruff with `E,F,I,B,UP,DJ` at 100 columns.
- Type hints on service/selector signatures and model methods.
- Docstrings explain *why*, not *what*.
- No business logic in views; no HTTP concepts in services.
- Keep provider-specific code behind adapters.
