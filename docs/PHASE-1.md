# Phase 1 — Foundation, backend, frontend and document management

**Status: complete and verified.**  
Deliverable: a user can register, log in, create workspaces, upload documents, manage them, and see real dashboard data.

---

## 1. What was built

### Backend (Django 5.2 LTS, DRF, PostgreSQL 17)

| Module | Contents |
|---|---|
| `config/` | Settings split (`base`/`dev`/`test`/`prod`), URL routing, Celery app, health check |
| `apps/accounts` | Email-based custom user, manager, register/login/logout/me/CSRF, password validation |
| `apps/workspaces` | `Workspace`, `WorkspaceMembership`, roles, scoped selectors, create/update/delete services, object permissions |
| `apps/documents` | `Document` model, upload validation, local storage abstraction, SHA-256 de-duplication, list/search/filter, authorized download, delete + file cleanup |
| `apps/common` | Normalized error envelope, pagination, dashboard aggregation, health endpoint |
| `tests/` | 35 tests: auth, CSRF, isolation, roles, uploads, duplicates, downloads, dashboard, health |

### Frontend (React 19, TypeScript, Vite 8, Tailwind v4)

| Area | Contents |
|---|---|
| Auth | Login, register, session bootstrap, protected/public routes, CSRF-aware API client |
| Shell | Fixed sidebar, mobile drawer, theme toggle, user card, responsive layout |
| Dashboard | Real stat cards, recent documents, activity feed, onboarding state |
| Workspaces | Grid, create/edit/delete dialogs, empty and loading states |
| Document library | Drag-and-drop multi-file upload with progress, search, status filter, pagination, download, delete |
| Settings | Profile update, light/dark appearance, account info, sign out |
| UX | Toasts, inline field errors, skeletons, empty states, dark mode, keyboard-closable modals |

### Infrastructure

- Isolated Compose project `knowledgeos`: PostgreSQL 17 + pgvector on `127.0.0.1:5436`, Redis 7 on `127.0.0.1:6382`.
- Named volumes `knowledgeos_pgdata`, `knowledgeos_redisdata`.
- No existing database, container, port or project was modified.

---

## 2. Engineering concepts and why the code looks like this

### Thin views, services and selectors

A view's job is HTTP: authenticate, authorize, validate, serialize. Multi-step workflows live in `services.py`. Read queries with scoping live in `selectors.py`.

This matters because upload is not a one-liner: validate, checksum, check duplicates, write a file, insert a row, clean up on failure. Putting that in a view makes it untestable without HTTP and easy to duplicate. `upload_document()` can be called from a future Celery task or management command unchanged.

### Workspace isolation as a structural guarantee

Every workspace read starts here:

```python
def workspaces_for_user(user):
    return Workspace.objects.filter(memberships__user=user).annotate(
        document_count=Count("documents", distinct=True),
        role=Subquery(...),
    )
```

Documents follow the same rule (`workspace__memberships__user`). A developer cannot forget a `filter(owner=user)` because views never build their own queryset. Non-members get **404**, so the API does not confirm that a workspace exists.

### Custom user with email as the identifier

`username = None`, `USERNAME_FIELD = "email"`, a custom manager, and a case-insensitive unique constraint. Two identifiers create ambiguity in login, invitations and display; one canonical identifier avoids it.

### Sessions + CSRF instead of JWT

The SPA and API are same-origin (Vite proxy in dev, reverse proxy in prod). Session cookies are `HttpOnly` and `SameSite=Lax`; the CSRF cookie is readable so the client can echo `X-CSRFToken`. No token storage in JavaScript, no refresh-token rotation logic.

One subtlety: DRF rewrites `AuthenticationFailed` to **403** under session auth because it cannot send a `WWW-Authenticate` header. A dedicated `InvalidCredentials(APIException)` with `status_code = 401` keeps login semantics correct. This is covered by a test.

### UUID primary keys for domain models

Workspace and document ids are UUIDs: they can be generated before the database insert (needed to build the storage path), and they do not leak volume or ordering. Auth tables keep Django's bigint ids for compatibility with `AbstractUser`.

### SHA-256 de-duplication — and the race

The service computes the checksum while streaming the upload, then checks `(workspace, checksum)`. But two concurrent requests can both pass that check. The database constraint `UNIQUE(workspace_id, checksum_sha256)` is the real guard; the service catches `IntegrityError`, deletes the file it just wrote, and returns 409. The earlier check exists only to produce a clean error with the existing document id.

Duplicates are scoped per workspace: the same paper can legitimately exist in two projects.

### Magic bytes, not extensions

Extensions are user-controlled. A file named `paper.pdf` could be anything. Validation checks both:

1. The extension selects the parser and must be in the allowlist.
2. The first 4 KB must match the expected content (`%PDF-`, valid UTF-8, no NUL bytes, not detected as an archive/executable).

This is the boundary that Phase 2 parsers rely on. They will never receive a renamed binary.

### Storage abstraction and authorized downloads

`DocumentStorage` exposes `save`, `path`, `exists`, `delete`. Files live under `media/documents/workspaces/{workspace_id}/{document_id}/{safe_name}`. `path()` resolves the candidate and rejects anything outside the root, so a crafted key cannot escape.

`MEDIA_URL` is deliberately not routed. Every download goes through `GET /api/v1/documents/{id}/download/`, which re-checks membership and streams the file with `Content-Disposition: attachment` and `nosniff`. Deleting a document or workspace removes the stored file too — the database cascade cannot do that, so the service handles it explicitly.

### The status field is a contract, not decoration

`Document.status` already includes `queued`, `extracting`, `chunking`, `embedding`, `ready`, `failed`. Phase 1 only ever writes `uploaded`. The UI shows "Uploaded" honestly; it does not pretend a pipeline exists. Phase 2 workers will move documents through the same enum, and the API/UI will not need a redesign.

### Dashboard from real rows

`build_dashboard()` computes counts, storage, statuses and recent activity from actual queries. There is no `Activity` table yet: "recent activity" is the merge of recent uploads and workspace creations. This is honest and sufficient for Phase 1; conversations join the feed in Phase 3.

A real bug found here is worth remembering: `Document.Meta.ordering = ["-created_at"]` is added to `GROUP BY`, so `values("status").annotate(count=...)` produced one row per document, and the dict comprehension kept only the last count. Fix: `documents.order_by().values(...)`. The test that asserted `uploaded == 2` caught it.

### Frontend: server state vs UI state

TanStack Query owns server data (caching, invalidation, retries). Contexts are limited to auth, theme and toasts. After a mutation, the code invalidates exactly the affected keys (`workspaces`, `workspace`, `documents`, `dashboard`), which keeps counts and feeds consistent without a global store.

The API client centralizes CSRF bootstrapping, error normalization (`ApiError` with `fields`), and uploads via `XMLHttpRequest` because `fetch` cannot report upload progress.

---

## 3. Verification (actual results)

```text
backend:  uv run pytest
          35 passed in 1.42s

backend:  uv run ruff check .
          All checks passed!

frontend: npm run build
          ✓ 2299 modules transformed
          dist/assets/index-*.js   362.00 kB │ gzip: 110.81 kB
          ✓ built in 550ms

scripts/smoke_test.sh
          register → workspace → upload PDF + MD → duplicate 409
          → list/dashboard counts → download round-trip → delete → logout
          SMOKE TEST PASSED
```

Tests explicitly cover:

- case-insensitive duplicate registration and weak passwords
- CSRF enforcement on session-authenticated writes (403 without header, 201 with it)
- user B cannot list, read, upload to, or download from user A's workspace (404/403)
- viewer cannot rename a workspace, upload or delete documents
- fake PDF, disallowed extension, binary `.md`, oversized file rejected
- duplicate content 409 with `existing_document_id`; same content allowed in another workspace
- delete removes both the row and the file; workspace delete removes all files
- dashboard counts exclude other users' documents
- health endpoint

---

## 4. How to run and test it yourself

```bash
# terminal 1
docker compose up -d

# terminal 2
cd backend && uv run python manage.py runserver 127.0.0.1:8000

# terminal 3
cd frontend && npm run dev
```

Manual checklist:

1. Open http://127.0.0.1:5173 → register.
2. Create a workspace from the dashboard.
3. Upload a PDF and a Markdown file (drag-and-drop works).
4. Confirm both appear as **Uploaded**, sizes and dates are correct.
5. Upload the same file again → error toast, no duplicate row.
6. Search by filename; filter by status; download a file; open it.
7. Delete a document → row and file disappear.
8. Log out, log in as a second account → first account's workspace is not listed.
9. Toggle dark mode; resize to mobile width; open the sidebar drawer.
10. Run `./scripts/smoke_test.sh` while both servers are up.

---

## 5. Created files (all new — greenfield repository)

```
.env.example, .gitignore, docker-compose.yml, README.md, Makefile
backend/
  manage.py, pyproject.toml
  config/{__init__,celery,urls,wsgi,asgi}.py
  config/settings/{__init__,base,dev,test,prod}.py
  apps/common/{exceptions,pagination,models,serializers,views,dashboard}.py
  apps/accounts/{models,managers,serializers,views,urls,admin,apps}.py
  apps/workspaces/{models,selectors,services,permissions,serializers,views,urls,admin,apps}.py
  apps/documents/{models,validators,storage,services,selectors,serializers,views,urls,admin,apps}.py
  apps/*/migrations/0001_initial.py
  tests/{conftest,test_auth,test_workspaces,test_documents,test_dashboard}.py
frontend/
  index.html, package.json, tsconfig.json, vite.config.ts, public/favicon.svg
  src/{main,App}.tsx, src/styles/index.css, src/types.ts
  src/lib/{api,query,utils}.ts
  src/context/{Auth,Theme,Toast}Context.tsx
  src/components/ui/*.tsx (Button, Input, Card, Badge, Modal, ConfirmDialog,
    EmptyState, Skeleton, Avatar, Logo, ThemeToggle, PageHeader)
  src/components/layout/*.tsx (AppShell, AuthLayout, ProtectedRoute)
  src/components/dashboard/*.tsx (StatCard, ActivityFeed, RecentDocuments)
  src/components/workspaces/*.tsx (WorkspaceCard, WorkspaceFormDialog)
  src/components/documents/*.tsx (StatusBadge, DocumentTable, UploadDialog)
  src/pages/*.tsx (Login, Register, Dashboard, Workspaces, WorkspaceDetail,
    Settings, NotFound)
docs/{ARCHITECTURE,DATABASE,API,DECISIONS,DEVELOPMENT,PHASE-1,ROADMAP}.md
scripts/smoke_test.sh
```

---

## 6. Known limitations

- No AI features yet — by design.
- Filename search only; content search needs extraction.
- Single-owner UI; membership roles exist but there is no invite flow.
- No email verification, password reset, rate limiting or virus scanning.
- Local disk storage; no S3 adapter yet.
- No deployment configuration yet (Phase 5).
- Celery/Redis are wired but no tasks exist.

---

## 7. Knowledge check

Try these before moving on. Answers are collapsed.

<details>
<summary>1. Why does a non-member get 404 instead of 403 on another user's workspace?</summary>

403 confirms the resource exists. Since all reads are scoped by membership, a non-member simply cannot see the row, so 404 is both the natural ORM outcome and the safer response. It also prevents enumeration of workspace ids.
</details>

<details>
<summary>2. The upload service checks for a duplicate checksum, yet the database also has a unique constraint. Why both?</summary>

The application check produces a friendly 409 with the existing document id in the common case. The constraint is required for correctness under concurrency: two requests can pass the check at the same time. The service catches `IntegrityError` and cleans up the file it wrote.
</details>

<details>
<summary>3. Why is the CSRF cookie not HttpOnly, while the session cookie is?</summary>

The SPA must read the CSRF token to send it in `X-CSRFToken`; that is the double-submit pattern. The session cookie must never be readable by JavaScript. A stolen CSRF token alone is useless without the session cookie.
</details>

<details>
<summary>4. Why store the file before inserting the row, and what happens on failure?</summary>

The row needs the storage key, and the key includes the document UUID generated in Python. Validation and checksumming happen before any write. If the insert fails, the service deletes the file; if the file write fails, no row exists. Either way there is no half-created document.
</details>

<details>
<summary>5. Why is `Document.status` already an enum with pipeline stages if Phase 1 never uses them?</summary>

It is an API/UI contract. Phase 2 workers will update the same field as extraction, chunking and embedding progress. Defining it now avoids a breaking schema/API change and lets the frontend render future states without a redesign. Phase 1 only writes `uploaded`, so nothing is faked.
</details>

<details>
<summary>6. What does the dashboard `GROUP BY` bug teach about Django?</summary>

Model `Meta.ordering` is included in aggregation queries. `values("status").annotate(Count("id"))` grouped by status **and** `created_at`, yielding one row per document; the dict kept the last value. Calling `.order_by()` clears the implicit ordering before aggregating.
</details>

### Exercises

1. Add an `editor` membership through the Django shell and confirm with tests/HTTP that the editor can upload but cannot rename the workspace.
2. Set `MAX_UPLOAD_SIZE_MB=1`, upload a 2 MB text file, and confirm the error message and status code.
3. Add an `ordering=original_filename` query to the document list and verify the whitelist rejects arbitrary field names.
