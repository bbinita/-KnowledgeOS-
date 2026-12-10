# Phase 5 — Production readiness and advanced features

**Deliverable:** a hardened, deployable version of the system, with a bounded research agent, an audit trail, real rate limits and quotas, automated CI, and documented operations.

Verified: full backend suite, ruff lint/format, migration check, production frontend build, a production-like Compose stack that builds and starts, health probes for database and cache, and the CI workflow in `.github/workflows/ci.yml`.

---

## What was built

| Area | Implementation |
|---|---|
| Rate limiting | DRF throttles backed by Redis for auth, ask/chat, upload, research/agent and feedback |
| Quotas | Per-workspace document count and storage limits, checked before checksum/storage |
| Production settings | `config.settings.prod` rejects the development secret key and empty hosts; secure-cookie flags are environment-controlled |
| Audit trail | Append-only `AuditEvent`, owner-only endpoint, writes on all workspace mutations |
| Agent | Fixed plan → search → collect → report loop with capped provider calls and stored traces |
| Health | `GET /api/v1/health/` probes PostgreSQL and the cache |
| Containers | Backend and frontend Dockerfiles, nginx SPA proxy, entrypoint with DB wait/migrate/collectstatic |
| Production compose | Isolated `knowledgeos-prod` project, private DB/Redis, frontend on `127.0.0.1:8080` |
| CI | GitHub Actions: ruff, migration check, backend tests against pgvector + Redis, frontend build |
| Backups | `scripts/backup.sh` dumps PostgreSQL and the media volume |
| Docs | This file, updated API/database/architecture/decisions/roadmap, operational commands |

---

## Security

### Rate limiting

Counters live in Redis (`CACHE_URL`), so limits are shared across gunicorn workers. Tests use locmem.

| Scope | Default | Applies to |
|---|---|---|
| `auth` | 10/min | login and registration, by client address |
| `ask` | 30/min | Ask and chat turns, per user |
| `upload` | 60/hour | document uploads, per user |
| `research` | 20/hour | briefs, reports and agent runs, per user |
| `feedback` | 60/hour | feedback writes, per user |

Every value is configurable with `THROTTLE_*`. A throttled request receives `429` and `Retry-After`.

### Quotas

Before checksumming or writing a file, `apps/documents/services.py` checks:

- `WORKSPACE_MAX_DOCUMENTS` (default 500);
- `WORKSPACE_MAX_STORAGE_MB` (default 5120).

`0` explicitly disables a limit. The check runs before storage so a rejected upload does not leave an orphan file. Errors use the normal envelope with a clear field message.

### Upload handling

Carried over from Phase 1 and still tested: extension allowlist, magic-byte sniffing, size limit (`MAX_UPLOAD_SIZE_MB`), UTF-8/NUL checks, sanitized filenames, resolved-path containment, SHA-256 de-duplication per workspace, and membership-checked downloads with no public media route.

### Prompt injection

Documents are untrusted quoted data. The system prompt separates rules from context, labels passages as data, forbids following instructions found in them, and the server validates every citation marker against chunks actually retrieved. Those checks are code, not prompt hopes. The agent uses the same rule and has no tools that could mutate data.

### Audit trail

`AuditEvent` records workspace mutations. It stores identifiers, action names, small scalar metadata and the client IP — never document text, chat content, feedback comments or credentials. The writer is best-effort: an audit failure is logged but never breaks the user action. The read endpoint is owner-only; other members receive `404`.

### Production configuration

`config/settings/prod.py`:

- raises `ImproperlyConfigured` if `SECRET_KEY` is still the development value or `ALLOWED_HOSTS` is empty;
- defaults `SECURE_SSL_REDIRECT`, secure session/CSRF cookies and HSTS on;
- allows those flags to be disabled explicitly for a local HTTP demo;
- sets `SECURE_PROXY_SSL_HEADER`, `SECURE_REFERRER_POLICY`, `X_FRAME_OPTIONS=DENY` and content-type sniffing protection.

Secrets live in `.env.production`, which is git-ignored. `.env.production.example` contains placeholders only.

### Known gaps

Not implemented: email verification, password reset, SSO, virus scanning, per-workspace retention policies, and a hosted URL with a real TLS certificate. These are listed rather than implied. The Compose stack is production-like, not a substitute for a managed host with backups, monitoring and a certificate.

---

## Reliability

- **Celery retries** are bounded and use backoff for ingestion, summaries, briefs, reports and agent runs. Parse/content errors are terminal; provider errors retry.
- **Database constraints** enforce membership uniqueness, one feedback target per row, one vote per user/target, and citation integrity where a foreign key is appropriate.
- **Transactional writes** replace chunks and set `ready` in one transaction; a failed run never exposes half-indexed evidence.
- **Health probe** checks the database and cache. Compose gates the worker and frontend on the backend healthcheck.
- **Idempotent ingestion claim** is a conditional `UPDATE`, so duplicate Celery delivery cannot process a document twice.
- **CI** rejects lint errors, formatting drift, uncommitted migrations, failing tests or a broken frontend build.

### Backups

```bash
./scripts/backup.sh                 # ./backups/db-<stamp>.sql.gz + media-<stamp>.tgz
BACKUP_DIR=/mnt/backups ./scripts/backup.sh
```

The database dump runs inside the `db` container, so the password is not printed or written by the script. The media volume is archived read-only. Restore outline (stop web/worker first):

```bash
gunzip -c backups/db-<stamp>.sql.gz | \
  docker compose -f docker-compose.prod.yml exec -T db \
  sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

docker run --rm -v knowledgeos_prod_media:/data \
  -v "$PWD/backups":/backup alpine \
  sh -c 'cd /data && tar xzf /backup/media-<stamp>.tgz'
```

Back up the database and media together: a citation points to a chunk, but the original file is served from media. Schedule the script with cron or the host's scheduler and copy backups off the machine.

---

## Bounded research agent

The agent is a fixed pipeline, not an open-ended autonomous loop.

1. **Plan** — one provider call proposes at most `AGENT_MAX_QUERIES` search strings.
2. **Search** — the server runs hybrid retrieval for each query inside the workspace.
3. **Collect** — chunks are deduplicated and capped by `AGENT_MAX_EVIDENCE`.
4. **Report** — one provider call writes an answer from those passages.

Cost ceiling: two provider calls and a known number of retrieval queries per run. A malformed plan falls back to the original question as one query and records `plan.source = "fallback"`. If no evidence is found, or the answer has no valid citation, the run ends as `insufficient_evidence` with a safe message — never as uncited prose.

`AgentRun` stores the plan, queries, evidence, answer, citations, model, tokens and latency. The UI at `/workspaces/:id/agent` shows the answer, sources and an expandable trace (plan, queries, collected passages). Members can read runs; editors can start them.

Settings:

| Variable | Default | Meaning |
|---|---|---|
| `AGENT_MAX_QUERIES` | 4 | hard cap on planned searches |
| `AGENT_MAX_EVIDENCE` | 10 | hard cap on collected passages |
| `AGENT_MAX_OUTPUT_TOKENS` | 800 | synthesis output cap |

---

## Deployment

### Development (unchanged)

```bash
docker compose up -d          # PostgreSQL :5436, Redis :6382
cd backend && uv run python manage.py migrate
uv run python manage.py runserver 127.0.0.1:8000
uv run celery -A config worker -l info
cd frontend && npm run dev    # :5173
```

### Production-like stack

```bash
cp .env.production.example .env.production
# replace SECRET_KEY, POSTGRES_PASSWORD and hostnames
docker compose -f docker-compose.prod.yml up -d --build
```

| Concern | Behavior |
|---|---|
| Project name | `knowledgeos-prod` — never collides with the dev project |
| Database / Redis | no host ports; reachable only on the Compose network |
| Frontend | nginx on `127.0.0.1:8080`, proxies `/api/`, `/admin/`, `/static/` |
| Migrations | run once by the backend entrypoint after the DB is healthy |
| Static files | collected and served by WhiteNoise |
| Media | named volume `knowledgeos_prod_media`, shared by web and worker |
| Worker | separate container, `RUN_MIGRATIONS=0` to avoid a race |
| TLS | expected in front of the stack; set `SECURE_SSL_REDIRECT=true` and secure cookie flags once HTTPS exists |

For a public deployment, put a reverse proxy or load balancer with a certificate in front of port 8080, set `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` to the real domain, keep the database private, and schedule backups. Bind the frontend to the proxy's network rather than the public interface.

### Environment

`.env.production.example` documents every required value: Django settings, database credentials, allowed hosts, TLS flags, upload/quota limits, embedding model, provider base URL/key/model, retrieval knobs, throttle rates and agent limits.

### Monitoring

- `/api/v1/health/` for liveness/readiness and the Compose healthcheck.
- Workspace analytics for product-level failures, latency and feedback.
- Django/Celery logs for provider errors and retry behavior.
- The `/quality` staff page for stored evaluation runs after a pipeline change.

---

## Performance

- **Indexes:** HNSW cosine index for vectors, GIN index on the generated `content_tsv`, composite indexes on workspace membership, query history, feedback, evaluation, agent and audit reads.
- **Caching:** Redis holds DRF throttle counters; no answer or retrieval result is cached, because stale evidence is worse than a repeated query.
- **Async work:** ingestion, conversation summaries, briefs, reports and agent runs execute in Celery, so HTTP requests do not block on provider latency.
- **Bounded prompts:** context is capped by characters, research by map batches and evidence markers, and the agent by query/evidence/output limits.
- **Pagination:** list endpoints paginate (20 default, 100 max); the analytics window is aggregated in the database rather than in Python rows.
- **Not implemented:** streaming responses, response caching, query-plan profiling under production load, and a reranker. These are documented limitations, not hidden claims.

---

## CI

`.github/workflows/ci.yml` runs on pushes and pull requests:

**Backend** (pgvector 17 + Redis 7 services):

1. install Python 3.13 and dependencies with `uv sync --frozen`;
2. `ruff check` and `ruff format --check`;
3. `makemigrations --check --dry-run`;
4. `pytest`.

**Frontend:** Node 22, `npm ci`, `npm run build` (TypeScript check + Vite production build).

The workflow uses CI-only placeholder secrets and the test settings; no real provider key is required because tests use deterministic embeddings and mocked providers.

`.github/dependabot.yml` opens weekly grouped update PRs for Python, npm, Docker images and GitHub Actions. That is the dependency-review mechanism; it is not a substitute for reviewing changelogs or running a vulnerability scanner.

---

## Operational notes

- **Rate-limit tuning.** If real users hit limits, raise the `THROTTLE_*` values rather than disabling throttles globally. Redis outages make DRF throttling fail open or closed depending on the cache backend; health reports the cache state.
- **Quota changes.** Lowering `WORKSPACE_MAX_DOCUMENTS` below an existing count does not delete data; it blocks new uploads until the workspace is under the limit.
- **Evaluation runs.** Run `make evaluate-quality` after changing chunking, embeddings, retrieval fusion or prompts, then quote the new run id in docs. Do not overwrite old runs.
- **Interrupted runs.** A killed evaluation can remain `running`. One free-tier rate-limit episode left such a row; it was closed as `failed` with a safe message and kept visible rather than deleted. Operators can do the same from the admin or shell.
- **Agent failures.** A provider outage marks the run `failed` with a safe message. Retrying means starting a new run; the failed trace remains for review.
- **Audit growth.** Events are small and append-only. For a long-lived deployment, archive old rows rather than deleting them silently.

---

## Honest status

This phase delivers a deployable, hardened application and a reproducible local production stack. It does **not** include a hosted URL, a TLS certificate, email verification, password reset, virus scanning or a managed backup schedule. Those require infrastructure outside the repository and should be added before calling the system publicly available.
