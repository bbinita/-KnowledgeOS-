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
    D --> C[Celery worker]
    C --> P
    C <--> R[(Redis broker)]
    C --> E[Local embedding model]
    S --> L[LLM API]
```

In development the SPA calls `/api/v1` on the Vite origin; Vite proxies to Django, so cookies and CSRF are same-origin. In the production-like stack, nginx serves the built SPA and proxies `/api`, `/admin/` and `/static/` to gunicorn.

Document text leaves the machine only during generation, as the passages selected for one question. Embeddings are computed locally.

---

## Layers and responsibilities

| Layer | Location | Responsibility | Must not |
|---|---|---|---|
| Views | `apps/*/views.py` | HTTP status codes, permissions, pagination, serialization | Contain multi-step business logic or raw storage access |
| Serializers | `apps/*/serializers.py` | Input validation and response shape | Perform side effects |
| Services | `apps/*/services.py` | Transactions, validation orchestration, file cleanup, logging | Know about HTTP requests/responses |
| Selectors | `apps/*/selectors.py` | Read queries, filtering, workspace scoping | Mutate data |
| Models | `apps/*/models.py` | Schema, constraints, invariants | Call external services |
| Integrations | `apps/integrations/` | LLM/embedding providers behind interfaces | Leak provider-specific types into services |
| Ingestion | `apps/documents/ingestion/` | extract → chunk → embed, with explicit failure semantics | Touch HTTP or render responses |
| Retrieval | `apps/retrieval/` | vector, keyword and hybrid ranking, workspace filters | Call an LLM or persist answers |
| RAG | `apps/rag/` | context assembly, prompting, citation validation, usage records | Bypass retrieval or trust model output |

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
    S->>DB: on_commit: status=queued
    S-)R[(Redis)]: ingest_document.delay(id)
    S-->>Vw: Document
    Vw-->>B: 201 JSON

    Note over R,P: Celery worker: extracting → chunking → embedding → ready/failed
```

If the database insert fails after the file is written, the service deletes the file. If the file write fails, no row exists. Validation happens before either. Ingestion is queued only after commit, so a worker can never see a rolled-back row. If the broker call fails, the document is marked `failed` instead of remaining `queued` forever.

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

Extraction and parsing consume only content that passed these checks. Ingestion never re-validates a path supplied by a client; it reads the stored key through the storage boundary.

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
  - protected: `/`, `/workspaces`, `/workspaces/:id`, `/workspaces/:id/ask`, `/workspaces/:id/chat`, `/workspaces/:id/agent`, `/workspaces/:id/analytics`, `/workspaces/:id/audit` (owner only), `/workspaces/:id/research`, `/workspaces/:id/research/study/:documentId`, `/workspaces/:id/research/reports/:reportId`, `/quality` (staff only), `/settings`
- Mutations invalidate the queries they affect (`workspaces`, `workspace`, `documents`, `dashboard`, `queries`, `conversations`, `briefs`, `reports`), so counts and feeds stay consistent without manual refresh.
- The document list polls every 2.5 s only while at least one document is in a processing state; when everything is `ready` or `failed`, polling stops.
- Brief and report queries poll every 3 s only while a generation is `queued` or `running`. Ready/failed artifacts stop polling.
- Citation rendering is shared: `components/citations/CitationText`, `CitationMarker` and `SourceList` are used by Ask, chat, study packs, reports and agent runs, so marker behaviour cannot drift between pages.
- Feedback is a shared control (`components/feedback/FeedbackButtons`) on answered Ask results and assistant chat messages. Helpful is a one-click upsert; not-helpful opens a small reason/comment dialog.
- Analytics, audit, agent and quality pages read the same stored rows the backend exposes; none of them draw synthetic series or placeholder metrics.

---

## Ingestion pipeline

`apps/documents/ingestion/`

| Module | Responsibility |
|---|---|
| `extraction.py` | PyMuPDF page-aware PDF text + UTF-8 text/Markdown, normalization, page offsets |
| `chunking.py` | paragraph → sentence → word splitting, overlap, page boundaries, token estimate |
| `pipeline.py` | CAS claim, status transitions, embed, atomic chunk replacement, failure marking |

Claiming is one conditional `UPDATE` (`status IN (uploaded, queued, failed)`), so duplicate delivery of the same Celery message cannot process a document twice. A `force` path exists for operators.

The new chunks and vectors are written in a single transaction that also sets `ready`. Old chunks are deleted inside that transaction. A failed run marks the document `failed` and leaves it out of retrieval, so stale evidence cannot be served.

Retries are bounded (`max_retries=2`): provider/runtime errors retry with backoff; parse/content errors are terminal. The document row is the source of truth for the UI, not the Celery result backend.

The model choices and evaluation are in [PHASE-2.md](PHASE-2.md); the RAG reasoning is in [RAG.md](RAG.md).

---

## Retrieval and grounding

`apps/retrieval/services.py` exposes `semantic_search`, `keyword_search`, `hybrid_search` and one `retrieve` entry point.

- All queries filter `workspace` and `document__status=ready`. Isolation is structural, not a caller responsibility.
- Semantic search uses `CosineDistance` over the HNSW index and a configurable similarity threshold.
- Keyword search uses the generated `content_tsv` column with OR-ed terms and `ts_rank`.
- Hybrid search fuses the two ranked lists with reciprocal rank fusion (`1 / (k + rank)`), which avoids comparing incompatible score scales.
- `document_ids` narrows retrieval without changing the mode.

`apps/rag/services.py` is the orchestration boundary:

1. Refuse early if the workspace has no ready documents (no LLM call).
2. Retrieve passages and build a character-bounded, numbered context.
3. Call the provider with a system prompt that treats documents as untrusted data.
4. Validate every citation marker against the retrieved list; drop inventions.
5. Persist `RagQuery` + `AnswerCitation` rows, including failures, token usage and latency split.

Provider errors become `503` with `llm_unavailable` or `llm_not_configured`; "no evidence" stays a `200` with status `insufficient_evidence`. Those are different product states.

The status enum (`uploaded → queued → extracting → chunking → embedding → ready/failed`) is stored in the database, so the API contract did not change when workers started driving it.

---

## Conversation memory

`apps/conversations/services.py` owns multi-turn chat. A conversation belongs to `(workspace, created_by)`; membership grants access to documents, not to another member's chat history. Every read is filtered by the requesting user, so a colleague receives `404`, not an empty thread.

A turn is appended under `SELECT ... FOR UPDATE` on the conversation row. `Message.seq` is a per-conversation sequence number, and a unique constraint on `(conversation, seq)` prevents interleaving. If the latest message is an unanswered user question, a second send returns `409`.

Context is assembled from two bounded sources:

1. the rolling `summary` (older turns), and
2. messages after `summary_seq`, capped by `CONVERSATION_CONTEXT_MESSAGES` and `CONVERSATION_CONTEXT_CHARS`.

With any context present, a small temperature-0 call rewrites the follow-up into a standalone retrieval query. The original question is still what gets answered. The rewritten query is stored in `RagQuery.metadata.retrieval_question`; the answer prompt receives the recent messages explicitly marked as **non-evidence**.

When unsummarized messages outgrow the recent window plus a buffer, a Celery task folds older batches into the summary and advances `summary_seq`. A provider failure leaves the previous summary intact — memory degrades gracefully rather than blocking the chat.

---

## Research pipelines

`apps/research/` turns ready documents into cited artifacts.

Both briefs and reports use map-reduce over character-bounded batches (`RESEARCH_BATCH_CHARS`, default 6000, at most `RESEARCH_MAX_BATCHES_PER_DOCUMENT`, default 8). When a document exceeds the batch cap, batches are sampled evenly across the document rather than truncating it, and the metadata records `sampled`, `batches`, `total_batches`.

1. **Map** — each batch is sent as numbered passages and must return strict JSON (section summary, findings, terms). Every marker is validated against the passages in that batch; a note with no valid marker is dropped.
2. **Globalize** — `EvidenceIndex` assigns one global marker per chunk, renumbering per-batch markers into a single list capped at `RESEARCH_MAX_EVIDENCE`. Citation snapshots carry chunk/document ids, filename, page range and a quote.
3. **Study call** — for a brief, a second bounded call produces flashcards and quiz items whose `source` must exist in the evidence list.
4. **Reduce** — for a report, one call receives per-document notes plus the evidence list and returns exactly seven sections. Section text is validated again; only cited sections contribute citations.

A brief with no surviving citation fails; a report with no surviving marker in any section fails. Both are persisted as `failed` with a safe message, not returned as uncited content.

Reports store `document_ids` as a snapshot rather than foreign keys, so an artifact remains readable after a source document is deleted. Deleting a report is limited to its author or the workspace owner; reading is allowed to every member.

Generation runs in Celery (`generate_document_brief_task`, `generate_research_report_task`) with bounded retries. The row status (`queued → running → ready/failed`) is the API contract the UI polls.

---

## Evaluation and observability

`apps/evaluation/` is a measurement pipeline, not a second RAG implementation. It seeds the hand-checked corpus through the same chunking and embedding code as ingestion, runs the same `retrieve` and `answer_question` functions, stores the results, and deletes the temporary workspace.

- `dataset.py` loads and validates the JSON, creates a throwaway user/workspace, and inserts documents/chunks/vectors.
- `metrics.py` defines relevance: a chunk is relevant when it belongs to the expected document and contains an expected phrase. Precision@K, Recall@K, MRR and hit rate are deterministic.
- `judge.py` asks the configured chat model for a strict JSON score on faithfulness, relevance, completeness and citation support, and stores the raw judge output. Malformed scores fail the judge for that question rather than inventing a number.
- `services.py` runs each retrieval mode, then one answer pass, and writes an immutable `EvaluationRun`.
- `evaluate_retrieval` and `evaluate_quality` are the operator entry points; the staff-only API exposes stored runs to the frontend.

The workspace analytics endpoint (`apps/common/analytics.py`) aggregates `RagQuery`, `UserFeedback`, `Document`, `DocumentBrief` and `ResearchReport` rows for a 7/30/90-day window. Latency percentiles are computed from stored samples; token totals come from provider usage. Nothing is extrapolated.

The dashboard adds four seven-day counters (questions, failures, helpful and not-helpful votes). A workspace with no traffic shows zeros.

## Feedback

`apps/feedback/` stores one row per `(user, target)`, where the target is a `RagQuery` or an assistant `Message`. A database check constraint enforces exactly one target, and unique constraints turn the endpoint into an upsert. A helpful vote clears the reason; a not-helpful vote may carry a reason and a comment.

RAG query and chat message serializers attach `my_feedback` for the requesting user only. Feedback is private input to quality review: the analytics endpoint aggregates counts and reasons, while the audit trail records that feedback happened without storing the comment.

## Bounded research agent

`apps/agent/` is intentionally not an open-ended autonomous loop.

1. **Plan** — one provider call returns at most `AGENT_MAX_QUERIES` search strings. Malformed output falls back to the original question and records `plan.source = "fallback"`.
2. **Search** — the server executes hybrid retrieval for each query inside the workspace.
3. **Collect** — chunks are deduplicated and capped by `AGENT_MAX_EVIDENCE`.
4. **Report** — one provider call writes a cited answer from those passages. Markers are validated against the passages actually sent; an uncited answer becomes `insufficient_evidence`.

A run therefore costs at most two provider calls and a fixed number of retrieval queries. `AgentRun` stores the plan, queries, evidence, answer, citations and usage so the trace can be reviewed. Runs execute in Celery with bounded retries; the API exposes list/detail to members and creation to editors.

## Audit trail

`apps/audit/` writes an append-only `AuditEvent` for workspace mutations: creation/update/deletion, document upload/download/delete, conversation creation/deletion, brief/report queueing and deletion, agent queueing and feedback submission.

- Events store identifiers, action names, small scalar metadata and the client IP.
- They never store document text, chat content, feedback comments or credentials.
- The workspace FK is `SET_NULL` and the workspace name/actor email are snapshotted, so the trail remains readable after deletion.
- Audit writes catch and log their own failures; a broken audit write must not fail the user action.
- The read endpoint is owner-only and returns `404` to other members.

## Production topology

The development stack and the production-like stack are separate Compose projects:

| Concern | Development (`docker-compose.yml`) | Production-like (`docker-compose.prod.yml`) |
|---|---|---|
| Project name | `knowledgeos` | `knowledgeos-prod` |
| PostgreSQL | `127.0.0.1:5436` | internal only |
| Redis | `127.0.0.1:6382` | internal only |
| Frontend | Vite on `:5173` | nginx on `127.0.0.1:8080` |
| Backend | `runserver :8000` | gunicorn behind nginx |
| Worker | local Celery | Celery container, 2 concurrency |
| Static files | Django dev | WhiteNoise from collected staticfiles |

The backend image runs migrations once through `docker/entrypoint.sh`, waits for PostgreSQL, and collects static files only for the gunicorn process. The worker sets `RUN_MIGRATIONS=0` to avoid a race. Media lives on a named volume shared by web and worker.

Health is `GET /api/v1/health/`: it probes the database and cache. The Compose healthcheck gates the worker and frontend on the backend becoming healthy.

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
| Prompt injection in documents | Passages labeled as untrusted JSON data; conversation context labeled as non-evidence; no tools available to the model; citations must map to retrieved chunks |
| Invented citations | Server-side marker validation before persistence and display, including map-reduce research output |
| Cross-workspace retrieval | Every retrieval queryset filters workspace + ready status; RAG never accepts chunk ids from the client |
| Private chat history | Conversations scoped to `(workspace, created_by)`; non-creators receive 404 |
| Research data leakage | Briefs/reports are workspace-readable only; generation requires editor; delete limited to author or owner |
| Provider outage | Explicit 503 + persisted failed query or failed generation; never a fabricated answer |
| Abuse and cost spikes | Per-user/IP DRF throttles in Redis for auth, ask/chat, upload, research/agent and feedback |
| Workspace resource exhaustion | Per-workspace document-count and storage quotas enforced before checksumming/storage (`0` disables a limit) |
| Feedback tampering | Feedback is scoped to the caller's own query or conversation; another user's target returns 404 |
| Agent runaway cost | Fixed plan/search/collect/report loop, capped provider calls, capped evidence and retrieval queries |
| Audit tampering | Application code only creates events; reads are owner-only; no text/comment content is stored |
| Production misconfiguration | `prod.py` refuses the development secret key; secrets come from `.env.production`, which is git-ignored |

Not yet implemented: email verification, password reset, virus scanning, per-workspace retention policies, SSO, and a hosted deployment URL. These are listed honestly rather than implied.
