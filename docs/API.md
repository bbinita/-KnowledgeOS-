# API reference

Base path: `/api/v1`  
Interactive schema: `GET /api/docs/` (Swagger UI) · raw OpenAPI: `GET /api/schema/`

## Conventions

- JSON request/response bodies, except document upload (`multipart/form-data`).
- Authentication: Django session cookie. The SPA obtains it via login/register.
- Writes require `X-CSRFToken`, matching the `csrftoken` cookie.
- Timestamps are ISO-8601 UTC.
- Lists are paginated: `{ "count", "next", "previous", "results" }`. Default page size 20, max 100 (`page_size` query parameter).
- Errors use one envelope:

```json
{
  "error": {
    "message": "Validation failed.",
    "code": "request_failed",
    "fields": { "name": ["This field is required."] }
  }
}
```

Status codes: `200` OK, `201` created, `202` accepted (async generation queued), `204` no content, `400` validation, `401` invalid credentials, `403` forbidden/CSRF, `404` not found or not a member, `409` conflict, `429` throttled, `503` dependency unavailable (LLM/embedding provider), `500` server error.

Authenticated writes are rate-limited per user and IP in Redis-backed buckets: auth `10/min`, ask/chat `30/min`, uploads `60/hour`, research/agent generation `20/hour`, feedback `60/hour`. A `429` includes DRF's `Retry-After` header. Rates are configurable with `THROTTLE_*` environment variables.

---

## Authentication

### `GET /auth/csrf/` (public)

Sets the `csrftoken` cookie and returns it. Call before the first write if the cookie is absent.

```json
{ "csrfToken": "..." }
```

### `POST /auth/register/` (public)

```json
{
  "email": "ada@example.com",
  "password": "Str0ngPass!23",
  "first_name": "Ada",
  "last_name": "Lovelace"
}
```

`201` → user object. Logs the user in and rotates the session/CSRF cookies.

Password rules: minimum 8 characters plus Django's similarity, common-password and numeric checks. Duplicate email returns `400` with `fields.email`.

### `POST /auth/login/` (public)

```json
{ "email": "ada@example.com", "password": "Str0ngPass!23" }
```

`200` → user object. Invalid credentials return `401` with a deliberately generic message.

### `POST /auth/logout/`

`204`. Requires session + CSRF.

### `GET /auth/me/` · `PATCH /auth/me/`

Returns the current user. `PATCH` accepts `first_name`, `last_name`.

```json
{
  "id": "1",
  "email": "ada@example.com",
  "first_name": "Ada",
  "last_name": "Lovelace",
  "display_name": "Ada Lovelace",
  "is_staff": false,
  "date_joined": "2026-12-06T15:00:00Z"
}
```

`is_staff` is read-only. It gates the global evaluation pages; workspace roles are independent of it.

---

## Health

### `GET /health/` (public)

```json
{
  "status": "ok",
  "database": "ok",
  "cache": "ok",
  "version": "0.1.0"
}
```

Runs `SELECT 1` and a cache set/get probe. Returns `503` with `"status": "degraded"` if the database check fails; a cache failure is reported as `"cache": "error"` but does not by itself fail the probe.

---

## Workspaces

### `GET /workspaces/`

Paginated list of workspaces the current user belongs to.

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "4309b4e0-22d4-4a6a-a238-af140a4ae8c1",
      "name": "Machine Learning Research",
      "description": "Papers and notes",
      "document_count": 7,
      "role": "owner",
      "created_at": "2026-12-06T15:00:00Z",
      "updated_at": "2026-12-06T15:10:00Z"
    }
  ]
}
```

### `POST /workspaces/`

```json
{ "name": "Machine Learning Research", "description": "Papers and notes" }
```

`201` → workspace. Creates the workspace and an `owner` membership atomically.

### `GET /workspaces/{id}/`

`200` for members. Non-members receive `404`.

### `PATCH /workspaces/{id}/`

Owner only. Accepts `name`, `description`. Editors/viewers receive `403`.

### `DELETE /workspaces/{id}/`

Owner only. `204`. Cascades documents, memberships and stored files.

---

## Documents

### `GET /workspaces/{id}/documents/`

Query parameters:

| Parameter | Values | Notes |
|---|---|---|
| `page` | integer | pagination |
| `page_size` | 1–100 | default 20 |
| `search` | string | filename contains (case-insensitive) |
| `status` | `uploaded`, `queued`, `extracting`, `chunking`, `embedding`, `ready`, `failed` | exact match |
| `ordering` | `created_at`, `-created_at`, `original_filename`, `-original_filename`, `size_bytes`, `-size_bytes` | whitelist |

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "e0b7...",
      "workspace_id": "4309...",
      "original_filename": "attention-paper.pdf",
      "mime_type": "application/pdf",
      "size_bytes": 182331,
      "status": "ready",
      "page_count": 12,
      "error_message": "",
      "created_at": "2026-12-06T15:05:00Z",
      "updated_at": "2026-12-06T15:07:00Z"
    }
  ]
}
```

`search` matches filenames only. Content retrieval is a separate API used by question answering.

After upload, ingestion runs asynchronously: `uploaded` → `queued` → `extracting` → `chunking` → `embedding` → `ready` (or `failed`). The UI polls only while a document is processing.

### `POST /workspaces/{id}/documents/`

`multipart/form-data` with one `file` field. Owner/editor only.

Validation:

- extensions `.pdf`, `.txt`, `.md`, `.markdown`
- max size `MAX_UPLOAD_SIZE_MB` (default 25 MB)
- PDF signature `%PDF-` and detected `application/pdf`
- text must be UTF-8 without NUL bytes and not detected as a binary format
- SHA-256 must be unique within the workspace

`201` → document. With `INGEST_ON_UPLOAD=true` the status is `queued` by the time the response is serialized; a running Celery worker is required to reach `ready`. If the broker is unreachable, the document is marked `failed` with an explanatory `error_message`.

Duplicate content:

```json
{
  "error": {
    "message": "This document already exists in the workspace.",
    "code": "request_failed",
    "existing_document_id": "e0b7..."
  }
}
```

### `GET /documents/{id}/`

Member only. `404` for non-members.

### `DELETE /documents/{id}/`

Owner/editor only. `204`. Deletes the row and the stored file.

### `GET /documents/{id}/download/`

Member only. Streams the original file with `Content-Disposition: attachment`. `404` if the row is missing, the caller is not a member, or the stored file is gone.

---

## Ask (grounded RAG)

### `POST /workspaces/{id}/ask/`

Member only (owner, editor or viewer). Retrieval is restricted to `ready` documents in this workspace.

```json
{
  "question": "What does the paper say about hybrid retrieval?",
  "retrieval_mode": "hybrid",
  "top_k": 6,
  "document_ids": ["e0b7..."]
}
```

| Field | Required | Values |
|---|---|---|
| `question` | yes | 3–2000 characters |
| `retrieval_mode` | no | `hybrid` (default), `semantic`, `keyword` |
| `top_k` | no | 1–12; defaults to `RAG_TOP_K` |
| `document_ids` | no | up to 50 document UUIDs; narrows retrieval |

`200` → query record:

```json
{
  "id": "1f2e...",
  "question": "What does the paper say about hybrid retrieval?",
  "answer": "Hybrid search fuses vector and keyword rankings with reciprocal rank fusion [1].",
  "status": "answered",
  "retrieval_mode": "hybrid",
  "model": "qwen/qwen3.8-27b",
  "embedding_model": "BAAI/bge-small-en-v1.5",
  "latency_ms": 1581,
  "retrieval_latency_ms": 24,
  "generation_latency_ms": 1554,
  "prompt_tokens": 465,
  "completion_tokens": 40,
  "total_tokens": 505,
  "retrieved_chunk_count": 1,
  "error_message": "",
  "created_at": "2026-12-07T15:49:50Z",
  "my_feedback": null,
  "citations": [
    {
      "marker": 1,
      "chunk_id": "e0b7...",
      "document_id": "4309...",
      "filename": "hybrid-search.md",
      "chunk_index": 0,
      "page_start": 1,
      "page_end": 1,
      "quote": "Hybrid search runs both retrievers and combines their rankings...",
      "rank": 1,
      "score": 0.0325
    }
  ]
}
```

Status values:

| Status | Meaning |
|---|---|
| `answered` | at least one citation survived validation |
| `insufficient_evidence` | no documents, no results, model declared insufficient evidence, or no valid citations |
| `failed` | provider/configuration/runtime failure (paired with `503`) |

Citation markers that did not map to a retrieved passage are removed before the response. If none remain, `status` is `insufficient_evidence` and `citations` is empty, even though HTTP status is `200`.

Provider failures:

```json
{
  "error": {
    "message": "The language model is temporarily unavailable. Please try again.",
    "code": "llm_unavailable"
  }
}
```

`503` codes: `llm_unavailable`, `llm_not_configured`, `embedding_unavailable`, `rag_failed`. A missing key is `llm_not_configured` with an actionable message.

### `GET /workspaces/{id}/queries/`

Paginated **requesting user's** query history in the workspace, newest first. Membership grants document access, not access to another user's questions. Each item has the same shape as the ask response.

`my_feedback` is `null` when the caller has not voted, otherwise `{ "rating", "reason", "comment" }`. Assistant messages in conversations expose the same field.

---

## Feedback

Feedback targets either a one-off query or an assistant message. It is an **upsert per user and target**: voting again replaces the previous rating, reason and comment instead of adding a second row. A helpful vote clears the reason.

### `POST /workspaces/{id}/queries/{query_id}/feedback/`

### `POST /workspaces/{id}/messages/{message_id}/feedback/`

```json
{ "rating": "not_helpful", "reason": "wrong_citation", "comment": "Cited page 2, not 4." }
```

| Field | Required | Values |
|---|---|---|
| `rating` | yes | `helpful`, `not_helpful` |
| `reason` | no | `wrong_answer`, `wrong_citation`, `missing_information`, `other`, or `""` |
| `comment` | no | up to 2000 characters; do not paste confidential text |

`200` → the stored feedback:

```json
{
  "id": "d8a1...",
  "query_id": "1f2e...",
  "message_id": null,
  "rating": "not_helpful",
  "reason": "wrong_citation",
  "comment": "Cited page 2, not 4.",
  "created_at": "2026-12-10T15:00:00Z",
  "updated_at": "2026-12-10T15:00:00Z"
}
```

A user can only rate their own query, or an assistant message in a conversation they created. Anything else is `404`. Feedback writes are throttled at `60/hour` and recorded in the workspace audit trail without the comment text.

---

## Conversations

Conversations are private to their creator, even inside a shared workspace. Another member receives `404` for the conversation id.

### `GET /workspaces/{id}/conversations/`

Paginated list of the requesting user's conversations, newest activity first.

```json
{
  "id": "c1f4...",
  "workspace_id": "4309...",
  "title": "What does chlorophyll do?",
  "summary": "The user is comparing photosynthesis and respiration.",
  "has_memory": true,
  "message_count": 14,
  "summary_seq": 6,
  "last_activity_at": "2026-12-09T17:07:33Z",
  "created_at": "2026-12-09T17:07:30Z",
  "updated_at": "2026-12-09T17:08:01Z"
}
```

### `POST /workspaces/{id}/conversations/`

```json
{ "title": "Optional title" }
```

Title is optional. A blank title becomes `New chat`; the first question replaces it with a shortened version.

`201` → conversation.

### `GET` · `PATCH` · `DELETE /workspaces/{id}/conversations/{conversation_id}/`

`PATCH` accepts `{ "title": "New title" }` (1–200 characters). `DELETE` returns `204` and removes messages.

### `GET /workspaces/{id}/conversations/{conversation_id}/messages/`

Returns the thread in sequence order:

```json
{
  "count": 4,
  "truncated": false,
  "results": [
    {
      "id": "m1...",
      "conversation_id": "c1f4...",
      "role": "user",
      "content": "What does chlorophyll do?",
      "seq": 1,
      "status": "",
      "error_message": "",
      "model": "",
      "retrieval_mode": "",
      "latency_ms": null,
      "retrieval_latency_ms": null,
      "generation_latency_ms": null,
      "total_tokens": null,
      "retrieved_chunk_count": 0,
      "created_at": "2026-12-09T17:07:33Z",
      "citations": []
    }
  ]
}
```

The response is capped at 500 messages (`truncated` indicates the cap). Assistant messages carry the citations and usage fields of the `RagQuery` that produced them.

### `POST /workspaces/{id}/conversations/{conversation_id}/messages/`

```json
{
  "question": "And where does the energy get used?",
  "retrieval_mode": "hybrid",
  "top_k": 6,
  "document_ids": ["e0b7..."]
}
```

`question` is 3–2000 characters; the other fields match the ask endpoint.

`201` → turn:

```json
{
  "conversation": { "...": "updated conversation" },
  "user": { "...": "user message" },
  "assistant": { "...": "assistant message with citations" },
  "context_message_count": 2,
  "has_summary": false,
  "rewritten": true
}
```

`rewritten` is `true` when the follow-up was rewritten into a standalone retrieval query. The original question remains the canonical message; the rewritten query is stored in `RagQuery.metadata.retrieval_question`. The assistant message exposes `my_feedback`, the same shape as the ask response, so the chat can render the current vote.

Errors:

| Status | Code | Meaning |
|---|---|---|
| `409` | `conflict` | The previous user question has no answer yet |
| `503` | `llm_unavailable` / `llm_not_configured` | Provider failure; a failed assistant message is still stored |

Context is bounded by `CONVERSATION_CONTEXT_MESSAGES` and `CONVERSATION_CONTEXT_CHARS`. Older turns are folded into `summary` by a Celery task; the model never receives an unbounded transcript.

---

## Research: document briefs

Briefs are workspace-readable; generation requires owner/editor.

### `GET /workspaces/{id}/briefs/`

Paginated list of briefs for the workspace, newest update first. Each item is the full brief shape below.

### `GET` · `POST /workspaces/{id}/documents/{document_id}/brief/`

`GET` returns the brief for the document (`404` if none). `POST` creates or resets a brief and queues generation:

`202` → brief with `status: "queued"`:

```json
{
  "id": "b18c...",
  "document_id": "e0b7...",
  "filename": "photosynthesis.md",
  "status": "queued",
  "summary": "",
  "sections": [],
  "key_findings": [],
  "glossary": [],
  "flashcards": [],
  "quiz": [],
  "citations": [],
  "model": "",
  "total_tokens": null,
  "error_message": "",
  "metadata": {},
  "generated_at": null,
  "created_at": "2026-12-09T17:07:31Z",
  "updated_at": "2026-12-09T17:07:31Z"
}
```

Ready shape (abridged):

```json
{
  "status": "ready",
  "summary": "Chlorophyll absorbs sunlight [1].",
  "sections": [
    {
      "heading": "Pages 1",
      "summary": "Chlorophyll absorbs sunlight [1].",
      "page_start": 1,
      "page_end": 1,
      "markers": [1]
    }
  ],
  "key_findings": [{ "text": "Light limits the rate [1].", "markers": [1] }],
  "glossary": [
    { "term": "Chlorophyll", "definition": "A green pigment [1].", "markers": [1] }
  ],
  "flashcards": [
    { "front": "Where is chlorophyll?", "back": "In chloroplasts [1].", "source": 1, "markers": [1] }
  ],
  "quiz": [
    {
      "question": "What does chlorophyll absorb?",
      "options": ["Sunlight", "Glucose", "Oxygen", "Protein"],
      "answer_index": 0,
      "explanation": "It drives the light reactions [1].",
      "source": 1,
      "markers": [1]
    }
  ],
  "citations": [
    {
      "marker": 1,
      "chunk_id": "f92a...",
      "document_id": "e0b7...",
      "filename": "photosynthesis.md",
      "chunk_index": 0,
      "page_start": 1,
      "page_end": 1,
      "quote": "Chlorophyll is the green pigment..."
    }
  ],
  "model": "qwen/qwen3.8-27b",
  "total_tokens": 2335,
  "generated_at": "2026-12-09T17:07:38Z",
  "metadata": {
    "chunks": 1,
    "batches": 1,
    "total_batches": 1,
    "sampled": false,
    "evidence_count": 1
  }
}
```

Generation status: `queued`, `running`, `ready`, `failed`. Poll the detail endpoint while queued/running.

Errors: `400` if the document is not `ready`; `403` for viewers; `404` for non-members.

Markers outside the passages actually sent during generation are removed. A brief with no surviving citation is stored as `failed` rather than returning uncited study material.

---

## Research: reports

Reports are workspace-readable; creation requires owner/editor. They are generated asynchronously.

### `GET /workspaces/{id}/reports/`

Paginated list, newest first. Each item is the full report shape below.

### `POST /workspaces/{id}/reports/`

```json
{
  "title": "Energy conversion in cells",
  "focus": "Compare photosynthesis and respiration",
  "document_ids": ["e0b7...", "7a31..."]
}
```

| Field | Required | Notes |
|---|---|---|
| `title` | yes | 3–200 characters |
| `focus` | no | up to 1000 characters |
| `document_ids` | no | up to 20 processed documents; omit to use every ready document |

`202` → report with `status: "queued"`:

```json
{
  "id": "r91d...",
  "title": "Energy conversion in cells",
  "focus": "Compare photosynthesis and respiration",
  "created_by": "3e2f...",
  "document_ids": ["e0b7...", "7a31..."],
  "status": "queued",
  "sections": {},
  "citations": [],
  "model": "",
  "total_tokens": null,
  "error_message": "",
  "metadata": {},
  "generated_at": null,
  "created_at": "2026-12-09T17:07:39Z",
  "updated_at": "2026-12-09T17:07:39Z"
}
```

Ready `sections`:

```json
{
  "introduction": "... [1]",
  "findings": "... [1][2]",
  "concepts": "... [2]",
  "comparisons": "The sources describe complementary processes [1][2].",
  "evidence": "... [1][2]",
  "limitations": "The sources do not quantify rates [1].",
  "conclusion": "... [1][2]"
}
```

`citations` are snapshots with the same fields as brief citations: `marker`, `chunk_id`, `document_id`, `filename`, `chunk_index`, `page_start`, `page_end`, `quote`.

If no marker survives validation in any section, generation fails with a safe message. `document_ids` is a snapshot; the report remains readable if a source document is deleted.

### `GET` · `DELETE /workspaces/{id}/reports/{report_id}/`

`GET` returns the report. `DELETE` returns `204` and is limited to the report author or the workspace owner (`403` otherwise). Viewers may read all reports in the workspace.

---

## Research agent

### `GET /workspaces/{id}/agent/`

Paginated runs in the workspace, newest first. Any member can read the trace; generation requires editor.

### `POST /workspaces/{id}/agent/run/`

Editor only. Queues one bounded run and returns `202` with the stored row.

```json
{ "question": "Compare how chunk overlap and page boundaries affect citations.", "max_queries": 4 }
```

| Field | Required | Values |
|---|---|---|
| `question` | yes | 3–2000 characters |
| `max_queries` | no | 1–8, additionally capped by `AGENT_MAX_QUERIES` (default 4) |

The server makes at most two provider calls per run: one plan call and one synthesis call. Retrieval runs once per planned query, and evidence is capped by `AGENT_MAX_EVIDENCE`. A malformed plan falls back to the original question as a single query and records `plan.source = "fallback"`.

### `GET /workspaces/{id}/agent/{run_id}/`

```json
{
  "id": "6b3c...",
  "question": "Compare how chunk overlap and page boundaries affect citations.",
  "status": "ready",
  "max_queries": 4,
  "plan": { "source": "model", "model": "qwen/qwen3.8-27b" },
  "queries": ["chunk overlap citation", "page boundary chunk citation"],
  "evidence": [
    {
      "chunk_id": "e0b7...",
      "document_id": "4309...",
      "filename": "chunking.md",
      "chunk_index": 1,
      "page_start": 1,
      "page_end": 1,
      "score": 0.0325,
      "similarity": 0.71,
      "quote": "Page boundaries matter for citations..."
    }
  ],
  "answer": "Overlap protects boundary sentences, while page-aware chunks keep citations honest [1].",
  "citations": [ /* same citation shape as RAG answers */ ],
  "model": "qwen/qwen3.8-27b",
  "total_tokens": 1204,
  "latency_ms": 4120,
  "error_message": "",
  "created_by_email": "ada@example.com",
  "started_at": "2026-12-10T15:00:00Z",
  "finished_at": "2026-12-10T15:00:04Z",
  "created_at": "2026-12-10T15:00:00Z"
}
```

Status values: `queued`, `running`, `ready`, `insufficient_evidence`, `failed`. `insufficient_evidence` is a successful run with no supported answer; `failed` means a provider or runtime error. Citations are validated against the evidence actually sent to the model, so an uncited answer is never returned as `ready`.

---

## Audit log

### `GET /workspaces/{id}/audit/`

Owner only. Paginated, append-only events newest first. Non-owners receive `404`, not an empty list.

```json
{
  "count": 1,
  "results": [
    {
      "id": "b41f...",
      "action": "document.uploaded",
      "workspace_name": "Machine Learning Research",
      "actor_email": "ada@example.com",
      "target_type": "document",
      "target_id": "4309...",
      "metadata": { "filename": "attention.pdf", "size_bytes": 5242880 },
      "ip_address": "127.0.0.1",
      "created_at": "2026-12-10T15:00:00Z"
    }
  ]
}
```

Actions include `workspace.created|updated|deleted`, `document.uploaded|deleted|downloaded`, `conversation.created|deleted`, `brief.queued`, `report.queued|deleted`, `agent.queued` and `feedback.submitted`. The trail stores identifiers and small metadata only — never document text, chat content or comments.

---

## Evaluation (staff only)

### `GET /evaluation/runs/`

Paginated stored runs, newest first. This is a global quality artifact, not workspace data, so it requires `is_staff`. List items omit `per_question`.

### `GET /evaluation/runs/{run_id}/`

Includes config, retrieval metrics per mode, answer metrics and per-question rows (retrieved chunks, citations, judge output).

```json
{
  "id": "579e...",
  "dataset_name": "KnowledgeOS retrieval smoke set (hand-checked)",
  "status": "completed",
  "config": {
    "top_k": 5,
    "chunk_size": 1400,
    "overlap": 200,
    "embedding_model": "BAAI/bge-small-en-v1.5",
    "chat_model": "qwen/qwen3.8-27b",
    "modes": ["semantic", "hybrid", "keyword"]
  },
  "retrieval_metrics": {
    "hybrid": {
      "summary": { "questions": 11, "precision": 0.273, "recall": 1.0, "mrr": 0.955, "hit_rate": 1.0 }
    }
  },
  "answer_metrics": {
    "summary": { "questions": 11, "judged": 11, "faithfulness": 1.0, "citation_precision": 0.97 }
  },
  "per_question": [ /* full trace */ ],
  "error_message": "",
  "started_at": "2026-12-10T15:40:10Z",
  "finished_at": "2026-12-10T15:42:45Z",
  "created_at": "2026-12-10T15:40:10Z"
}
```

Runs are created by `manage.py evaluate_quality` / `evaluate_retrieval`, not by the API. Status is `running`, `completed` or `failed`.

---

## Analytics

### `GET /workspaces/{id}/analytics/?days=30`

Member only. `days` accepts `7`, `30` or `90`; anything else falls back to `30`. Every value is aggregated from stored rows in the window, and empty windows return zeros or `null` — no synthetic trend.

```json
{
  "window_days": 30,
  "since": "2026-11-10T15:00:00Z",
  "queries": {
    "total": 42,
    "answered": 38,
    "insufficient_evidence": 3,
    "failed": 1,
    "failure_rate": 0.024,
    "answer_rate": 0.905,
    "daily": [{ "date": "2026-12-10", "count": 6 }]
  },
  "latency_ms": {
    "samples": 41,
    "p50": 1420.0,
    "p95": 3100.0,
    "average": 1610.0,
    "retrieval_average": 30.0,
    "generation_average": 1580.0
  },
  "tokens": { "total": 21000, "prompt": 18900, "completion": 2100, "average_per_query": 500.0 },
  "feedback": {
    "helpful": 9,
    "not_helpful": 2,
    "total": 11,
    "helpful_rate": 0.818,
    "by_reason": { "wrong_citation": 1, "missing_information": 1 }
  },
  "documents": { "total": 7, "storage_bytes": 5242880, "by_status": { "ready": 7 } },
  "generation_failures": { "briefs": 0, "reports": 1, "total": 1 }
}
```

Latency percentiles use linear interpolation over stored `latency_ms` samples. `cost` is intentionally absent: no paid provider is assumed.

---

## Dashboard

### `GET /dashboard/`

Everything is computed from real rows:

```json
{
  "workspace_count": 2,
  "document_count": 7,
  "storage_bytes": 5242880,
  "documents_by_status": { "ready": 6, "failed": 1 },
  "recent_documents": [ /* 5 most recent DocumentSerializer objects */ ],
  "recent_activity": [
    {
      "type": "document.uploaded",
      "at": "2026-12-06T15:05:00Z",
      "title": "attention-paper.pdf",
      "workspace_id": "4309...",
      "workspace_name": "Machine Learning Research"
    }
  ],
  "queries_7d": 12,
  "failed_queries_7d": 1,
  "helpful_feedback_7d": 4,
  "not_helpful_feedback_7d": 1
}
```

`recent_activity` merges document uploads and workspace creations, newest first, capped at 8. The four counters are scoped to the caller's workspaces and the last seven days; they are computed from stored query and feedback rows.

---

## Example session (curl)

```bash
BASE=http://127.0.0.1:8000/api/v1
JAR=/tmp/kos-cookies.txt

curl -c "$JAR" -b "$JAR" "$BASE/auth/csrf/"
TOKEN=$(awk '$6 == "csrftoken" { print $7 }' "$JAR")

curl -c "$JAR" -b "$JAR" \
  -H "X-CSRFToken: $TOKEN" -H "Content-Type: application/json" \
  -d '{"email":"ada@example.com","password":"Str0ngPass!23","first_name":"Ada"}' \
  "$BASE/auth/register/"

# The CSRF token rotates on login/register — re-read it.
TOKEN=$(awk '$6 == "csrftoken" { print $7 }' "$JAR")

curl -c "$JAR" -b "$JAR" \
  -H "X-CSRFToken: $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"Research"}' "$BASE/workspaces/"
```

`scripts/smoke_test.sh` performs this entire flow through the Vite proxy, including upload, duplicate rejection, download and cleanup.
