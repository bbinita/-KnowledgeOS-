# Architecture

## Goals

1. **Correctness over speed.** A working feature must be verifiable, not demo-ware.
2. **Grounded AI.** From Phase 2, every answer must be traceable to retrieved passages.
3. **Clear boundaries.** HTTP concerns, business logic, queries and provider integrations stay separate.
4. **Isolation by construction.** Workspace scoping is structural, not a filter each view must remember.
5. **Learnable.** Each layer is small enough to explain and test independently.

## Non-goals (for now)

- Microservices, event sourcing, or a generic plugin system.
- LangChain or similar orchestration frameworks before a concrete need is demonstrated.
- Serving media files through Django's static handler.

---

## System context

```mermaid
flowchart LR
    U[Browser] -->|HTTPS| W[React SPA]
    W -->|/api/v1, session cookie + CSRF| D[Django + DRF]
    D --> S[Service layer]
    S --> Q[Selectors / ORM]
    Q --> P[(PostgreSQL + pgvector)]
    S --> F[(Local document storage)]
    D -.Phase 2.-> C[Celery workers]
    C -.-> P
    C -.-> R[(Redis broker)]
    S -.Phase 2.-> L[LLM API]
    S -.Phase 2.-> E[Embedding model]
```

In development the SPA calls `/api/v1` on the Vite origin; Vite proxies to Django, so cookies and CSRF are same-origin. In production (Phase 5) nginx or the platform serves the built SPA and proxies `/api` to Django.

---

## Layers and responsibilities

| Layer | Location | Responsibility | Must not |
|---|---|---|---|
| Views | `apps/*/views.py` | HTTP status codes, permissions, pagination, serialization | Contain multi-step business logic or raw storage access |
| Serializers | `apps/*/serializers.py` | Input validation and response shape | Perform side effects |
| Services | `apps/*/services.py` | Transactions, validation orchestration, file cleanup, logging | Know about HTTP requests/responses |
| Selectors | `apps/*/selectors.py` | Read queries, filtering, workspace scoping | Mutate data |
| Models | `apps/*/models.py` | Schema, constraints, invariants | Call external services |
| Integrations | `integrations/` (Phase 2) | LLM/embedding providers behind interfaces | Leak provider-specific types into services |

### Example: upload path

```mermaid
sequenceDiagram
    participant B as Browser
    participant V as Vite proxy
    participant Vw as DRF view
    participant S as upload_document()
    participant St as DocumentStorage
    participant DB as PostgreSQL

    B->>V: POST /workspaces/{id}/documents/ (multipart)
    V->>Vw: same-origin request
    Vw->>Vw: session auth + CSRF + editor check
    Vw->>S: validate, checksum, persist
    S->>S: extension + magic bytes + size
    S->>S: SHA-256 stream
    S->>DB: duplicate check (workspace, checksum)
    S->>St: write file under workspaces/{ws}/{doc}/
    S->>DB: INSERT document (status=uploaded)
    S-->>Vw: Document
    Vw-->>B: 201 JSON
```

If the database insert fails after the file is written, the service deletes the file. If the file write fails, no row exists. Validation happens before either.

---

## Data isolation model

There is exactly one entry point for workspace reads:

```python
# apps/workspaces/selectors.py
def workspaces_for_user(user):
    return Workspace.objects.filter(memberships__user=user).annotate(...)
```

Document reads use the same idea through `documents_for_user(user)`, which filters on `workspace__memberships__user`. Consequences:

- A non-member receives **404**, not 403, so workspace existence is not leaked.
- Adding collaboration later requires no query changes: a membership row is the only grant.
- `owner` is an audit/ownership field, **not** the permission check.

Roles:

| Role | Read | Upload/delete documents | Rename/delete workspace |
|---|---|---|---|
| owner | ✅ | ✅ | ✅ |
| editor | ✅ | ✅ | ❌ |
| viewer | ✅ | ❌ | ❌ |

Object permissions (`IsWorkspaceMember`, `IsWorkspaceEditor`, `IsWorkspaceOwner`) provide defense in depth; scoped querysets are the primary control.

---

## Authentication and CSRF

- Custom user identified by **email** (`USERNAME_FIELD = "email"`), no username.
- Django session cookies (`HttpOnly`, `SameSite=Lax`), 14-day lifetime.
- CSRF cookie is readable by JavaScript (`CSRF_COOKIE_HTTPONLY = False`) so the SPA can echo it in `X-CSRFToken`.
- Flow:
  1. SPA calls `GET /api/v1/auth/csrf/` if no `csrftoken` cookie exists.
  2. Every write sends `X-CSRFToken`.
  3. `POST /auth/login/` and `/auth/register/` rotate the session and CSRF token; the response sets fresh cookies.
  4. `POST /auth/logout/` clears the session.
- Login failures return **401** via a dedicated `InvalidCredentials` exception. DRF normally rewrites `AuthenticationFailed` to 403 under session auth because no `WWW-Authenticate` header can be sent; the custom exception preserves correct semantics.

Why not JWT: tokens would need storage/rotation logic and add XSS exposure without functional benefit for a same-origin SPA. This can be revisited for a public API in Phase 5.

---

## File handling

- Files are written under `media/documents/workspaces/{workspace_id}/{document_id}/{safe_name}` with a sanitized name and UUID directories.
- `DocumentStorage.path()` resolves the path and rejects traversal outside the root.
- Downloads go through `GET /api/v1/documents/{id}/download/`, which re-checks membership and streams a `FileResponse` with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`.
- `MEDIA_URL` is intentionally not routed. There is no unauthenticated file URL.
- Upload validation:
  - extension allowlist: `.pdf`, `.txt`, `.md`, `.markdown`
  - size limit (default 25 MB)
  - PDF must start with `%PDF-` and be detected as `application/pdf`
  - text must be UTF-8, contain no NUL bytes, and not be detected as a binary format
- SHA-256 checksum is unique per workspace. Duplicate uploads return **409** with the existing document id. A database constraint resolves races.

Phase 2 will add extraction and parsing. The validator boundary stays the same; parsers receive only content that passed these checks.

---

## Error contract

Every API error has one shape:

```json
{
  "error": {
    "message": "Human-readable summary.",
    "code": "request_failed",
    "fields": { "file": ["File is too large. Maximum size is 25 MB."] }
  }
}
```

`fields` appears for validation errors. Conflict responses add `existing_document_id`. Unhandled exceptions are logged with a stack trace and returned as a generic 500 — internal details never leak.

---

## Frontend architecture

- **TanStack Query** owns server state: caching, retries, invalidation. No global Redux-style store.
- **Contexts** are limited to cross-cutting concerns: auth session, theme, toasts.
- **API client** (`src/lib/api.ts`) centralizes CSRF bootstrapping, error normalization and upload progress (XHR).
- **Design system** (`components/ui`) uses Tailwind v4 tokens with semantic colors (`bg-surface`, `text-muted`, `border-border`) that flip in dark mode.
- Routes:
  - public: `/login`, `/register`
  - protected: `/`, `/workspaces`, `/workspaces/:id`, `/settings`
- Mutations invalidate the queries they affect (`workspaces`, `workspace`, `documents`, `dashboard`), so counts and feeds stay consistent without manual refresh.

---

## Phase 2 extension points

The current boundaries were chosen to make the next phase additive:

| Phase 2 need | Existing seam |
|---|---|
| Text extraction | `documents.validators` already guarantees parser-safe input; add `ingestion/extractors/` |
| Chunking | New `DocumentChunk` model + `ingestion/chunking.py`, driven by configurable size/overlap |
| Embeddings | `integrations/embeddings/base.py` with a local `bge-small-en-v1.5` adapter (384-dim) |
| Vector search | `DocumentChunk.embedding vector(384)` + HNSW cosine index; dimension stored per chunk |
| Async pipeline | Celery is configured against Redis; `Document.status` already models each stage |
| RAG | `retrieval/` returns chunks; `rag/` builds prompts and validates citations against retrieved ids |
| Observability | `UsageRecord` + structured logs; latency measured around retrieval and generation |

The status enum (`uploaded → queued → extracting → chunking → embedding → ready/failed`) is already in the database, so the API contract does not change when workers start updating it.

---

## Security posture

| Threat | Control |
|---|---|
| Cross-workspace data access | Membership-scoped querysets + object permissions + 404 on non-members |
| CSRF | Session auth + `X-CSRFToken` enforced on writes |
| Malicious uploads | Extension allowlist + magic-byte sniffing + size limit + UTF-8/NUL checks |
| Path traversal | Sanitized filenames + resolved-path containment check |
| Unauthorized file access | No media route; downloads re-check membership |
| Secret leakage | Environment-only configuration; `.env` git-ignored |
| Error information leakage | Normalized error envelope; generic 500s |
| Password weakness | Django password validators (similarity, length, common, numeric) |

Not yet implemented (Phase 5): rate limiting, email verification, password reset, virus scanning, prompt-injection defenses, audit logging.
