# Database design

PostgreSQL 17 with the `pgvector` extension available. Phase 1 uses only relational tables; the vector column arrives with the ingestion pipeline in Phase 2.

## Entity relationship diagram (Phase 1)

```mermaid
erDiagram
    USER ||--o{ WORKSPACE : owns
    USER ||--o{ WORKSPACE_MEMBERSHIP : joins
    WORKSPACE ||--o{ WORKSPACE_MEMBERSHIP : grants
    WORKSPACE ||--o{ DOCUMENT : contains
    USER ||--o{ DOCUMENT : uploads

    USER {
        uuid id PK
        string email UK
        string password
        string first_name
        string last_name
        bool is_active
        datetime date_joined
    }

    WORKSPACE {
        uuid id PK
        uuid owner_id FK
        string name
        text description
        datetime created_at
        datetime updated_at
    }

    WORKSPACE_MEMBERSHIP {
        uuid id PK
        uuid workspace_id FK
        uuid user_id FK
        string role
        datetime created_at
    }

    DOCUMENT {
        uuid id PK
        uuid workspace_id FK
        uuid uploaded_by_id FK
        string original_filename
        string storage_key UK
        string mime_type
        bigint size_bytes
        string checksum_sha256
        string status
        int page_count
        text error_message
        jsonb metadata
        datetime processed_at
        datetime created_at
        datetime updated_at
    }
```

---

## Tables

### `accounts_user`

Custom user extending `AbstractUser` with `username = None`.

| Column | Type | Constraints |
|---|---|---|
| `id` | bigint | PK (Django default for auth tables) |
| `email` | varchar(254) | unique, lowercased on save |
| `password` | varchar(128) | Argon2/PBKDF2 hash |
| `first_name`, `last_name` | varchar(150) | blank allowed |
| `is_active`, `is_staff`, `is_superuser` | boolean | Django defaults |
| `date_joined`, `last_login` | timestamptz | |

Extra constraint: `UniqueConstraint(Lower("email"))` named `accounts_user_email_ci_unique`. The model lowercases on save, and the functional index guarantees case-insensitive uniqueness even for bulk operations that bypass `save()`.

**Why email-only:** one canonical identifier removes ambiguity between username and email in login, invitations and display logic.

### `workspaces_workspace`

| Column | Type | Constraints |
|---|---|---|
| `id` | uuid | PK, generated in Python |
| `owner_id` | bigint | FK → user, `ON DELETE CASCADE` |
| `name` | varchar(120) | not empty (serializer) |
| `description` | text | default `''` |
| `created_at` | timestamptz | auto |
| `updated_at` | timestamptz | auto |

Index: `(owner_id, created_at DESC)` for "my workspaces, newest first".

`owner` is an ownership/audit field. Authorization always goes through membership.

### `workspaces_workspacemembership`

| Column | Type | Constraints |
|---|---|---|
| `id` | uuid | PK |
| `workspace_id` | uuid | FK → workspace, cascade |
| `user_id` | bigint | FK → user, cascade |
| `role` | varchar(16) | `owner` / `editor` / `viewer` |
| `created_at` | timestamptz | auto |

Constraints:

- `UNIQUE(workspace_id, user_id)` — one role per user per workspace.
- Index `(user_id, workspace_id)` — the hot path for listing a user's workspaces.

**Why a membership table in Phase 1** even though collaboration is not exposed in the UI: every read is scoped through it. Adding an "invite" feature later becomes an insert, not a schema and query rewrite.

### `documents_document`

| Column | Type | Constraints |
|---|---|---|
| `id` | uuid | PK |
| `workspace_id` | uuid | FK → workspace, cascade |
| `uploaded_by_id` | bigint | FK → user, `ON DELETE SET NULL` |
| `original_filename` | varchar(255) | display name |
| `storage_key` | varchar(512) | unique; opaque relative path |
| `mime_type` | varchar(100) | canonical type from validation |
| `size_bytes` | bigint | positive |
| `checksum_sha256` | varchar(64) | hex digest |
| `status` | varchar(20) | state machine |
| `page_count` | int | null until extraction |
| `error_message` | text | populated on failure |
| `metadata` | jsonb | extractor-specific data |
| `processed_at` | timestamptz | null until ready |
| `created_at`, `updated_at` | timestamptz | |

Constraints and indexes:

- `UNIQUE(workspace_id, checksum_sha256)` — duplicate content in one workspace is rejected at the database level.
- `(workspace_id, created_at DESC)` — document library listing.
- `(status)` — filtering and future worker queries.

**Why the constraint, not just an application check:** two concurrent uploads can pass the `exists()` check simultaneously. The unique constraint is the source of truth; the service catches `IntegrityError` and returns 409.

**Status values:** `uploaded`, `queued`, `extracting`, `chunking`, `embedding`, `ready`, `failed`. Phase 1 writes `uploaded` only. The rest describe the Phase 2 pipeline, so the API contract will not change.

**Why `storage_key` instead of a `FileField`:** the storage layer is replaceable (local disk now, S3 later) and downloads are authorized views, not static URLs. The key is a relative path; the storage class resolves it safely.

---

## Phase 2 additions (designed, not yet migrated)

### `documents_documentchunk`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `document_id` | uuid | FK cascade |
| `workspace_id` | uuid | **denormalized** to filter vectors without joining documents |
| `chunk_index` | int | order within document |
| `content` | text | extracted passage |
| `token_count` | int | for prompt budgeting |
| `page_start`, `page_end` | int | citation fidelity (PDF) |
| `char_start`, `char_end` | int | offset into extracted text |
| `embedding` | `vector(384)` | dimension of `BAAI/bge-small-en-v1.5` |
| `embedding_model` | varchar(100) | which model produced the vector |
| `metadata` | jsonb | heading, section, extractor info |
| `content_tsv` | `tsvector` | generated column for hybrid search |

Constraints:

- `UNIQUE(document_id, chunk_index)`
- HNSW index: `CREATE INDEX ... USING hnsw (embedding vector_cosine_ops)`
- GIN index on `content_tsv`

**Dimension is a schema decision.** `vector(384)` is not a universal constant: OpenAI `text-embedding-3-small` is 1536, `bge-base` is 768. Changing the embedding model requires a new column dimension and a re-embedding migration. `embedding_model` is stored per chunk so mixed/partial states are detectable.

### Later tables

| Table | Purpose |
|---|---|
| `conversations_conversation` | chat session scoped to a workspace and user |
| `conversations_message` | role, content, token counts, latency, model |
| `conversations_sourcecitation` | message → chunk, page, quoted passage, rank/score |
| `feedback_userfeedback` | helpful/not helpful, wrong answer, wrong citation |
| `evaluation_*` | datasets, questions, runs, metric results |
| `analytics_usagerecord` | provider, model, prompt/completion tokens, cost, latency |

All future tables carry `workspace_id` where relevant so isolation remains a single join.

---

## Migrations

```bash
cd backend
uv run python manage.py makemigrations
uv run python manage.py migrate
```

Phase 2 will add the `vector` extension in its first migration:

```python
migrations.RunSQL("CREATE EXTENSION IF NOT EXISTS vector;")
```

The extension is already installed in the `pgvector/pgvector:pg17` image; this statement makes the dependency explicit and reproducible.

## Reset (development only)

```bash
docker compose down -v   # deletes knowledgeos_pgdata and knowledgeos_redisdata
docker compose up -d
cd backend && uv run python manage.py migrate
```

This deletes **only** the isolated KnowledgeOS volumes. Existing local databases and other Compose projects are untouched.
