# Database design

PostgreSQL 17 with the `pgvector` extension. Phase 1 introduced the relational core; Phase 2 adds chunks with vectors, a generated lexical index, and grounded query records. Phase 3 adds private conversations with rolling summaries, per-document study packs and multi-document reports. Phase 4 adds per-user answer feedback and immutable evaluation runs. Phase 5 adds the bounded agent's run traces and an append-only audit trail.

## Entity relationship diagram

```mermaid
erDiagram
    USER ||--o{ WORKSPACE : owns
    USER ||--o{ WORKSPACE_MEMBERSHIP : joins
    WORKSPACE ||--o{ WORKSPACE_MEMBERSHIP : grants
    WORKSPACE ||--o{ DOCUMENT : contains
    USER ||--o{ DOCUMENT : uploads
    DOCUMENT ||--o{ DOCUMENT_CHUNK : splits_into
    WORKSPACE ||--o{ DOCUMENT_CHUNK : scopes
    WORKSPACE ||--o{ RAG_QUERY : receives
    USER ||--o{ RAG_QUERY : asks
    RAG_QUERY ||--o{ ANSWER_CITATION : cites
    DOCUMENT_CHUNK ||--o{ ANSWER_CITATION : referenced_by
    DOCUMENT ||--o{ ANSWER_CITATION : snapshots
    WORKSPACE ||--o{ CONVERSATION : contains
    USER ||--o{ CONVERSATION : owns
    CONVERSATION ||--o{ MESSAGE : has
    RAG_QUERY ||--o| MESSAGE : produces
    DOCUMENT ||--o| DOCUMENT_BRIEF : summarized_by
    WORKSPACE ||--o{ DOCUMENT_BRIEF : scopes
    WORKSPACE ||--o{ RESEARCH_REPORT : receives
    USER ||--o{ RESEARCH_REPORT : authors
    WORKSPACE ||--o{ USER_FEEDBACK : receives
    USER ||--o{ USER_FEEDBACK : writes
    RAG_QUERY ||--o| USER_FEEDBACK : rated_query
    MESSAGE ||--o| USER_FEEDBACK : rated_message
    USER ||--o{ EVALUATION_RUN : runs
    WORKSPACE ||--o{ AGENT_RUN : contains
    USER ||--o{ AGENT_RUN : starts
    WORKSPACE ||--o{ AUDIT_EVENT : records
    USER ||--o{ AUDIT_EVENT : acts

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

    CONVERSATION {
        uuid id PK
        uuid workspace_id FK
        uuid created_by_id FK
        string title
        text summary
        int summary_seq
        int message_count
        datetime last_activity_at
        jsonb metadata
        datetime created_at
        datetime updated_at
    }

    MESSAGE {
        uuid id PK
        uuid conversation_id FK
        uuid rag_query_id FK
        string role
        text content
        int seq
        string status
        text error_message
        jsonb metadata
        datetime created_at
    }

    DOCUMENT_BRIEF {
        uuid id PK
        uuid document_id FK
        uuid workspace_id FK
        uuid created_by_id FK
        string status
        text summary
        jsonb sections
        jsonb key_findings
        jsonb glossary
        jsonb flashcards
        jsonb quiz
        jsonb citations
        string model
        int total_tokens
        text error_message
        jsonb metadata
        datetime generated_at
    }

    RESEARCH_REPORT {
        uuid id PK
        uuid workspace_id FK
        uuid created_by_id FK
        string title
        text focus
        jsonb document_ids
        string status
        jsonb sections
        jsonb citations
        string model
        int total_tokens
        text error_message
        jsonb metadata
        datetime generated_at
    }

    USER_FEEDBACK {
        uuid id PK
        uuid workspace_id FK
        uuid user_id FK
        uuid rag_query_id FK
        uuid message_id FK
        string rating
        string reason
        text comment
        jsonb metadata
    }

    EVALUATION_RUN {
        uuid id PK
        uuid created_by_id FK
        string dataset_name
        string status
        jsonb config
        jsonb retrieval_metrics
        jsonb answer_metrics
        jsonb per_question
        text error_message
        datetime started_at
        datetime finished_at
    }

    AGENT_RUN {
        uuid id PK
        uuid workspace_id FK
        uuid created_by_id FK
        text question
        string status
        int max_queries
        jsonb plan
        jsonb queries
        jsonb evidence
        text answer
        jsonb citations
        string model
        int total_tokens
        int latency_ms
        text error_message
        datetime started_at
        datetime finished_at
    }

    AUDIT_EVENT {
        uuid id PK
        uuid workspace_id FK
        string workspace_name
        uuid actor_id FK
        string actor_email
        string action
        string target_type
        string target_id
        jsonb metadata
        string ip_address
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

**Status values:** `uploaded`, `queued`, `extracting`, `chunking`, `embedding`, `ready`, `failed`. Phase 2 drives the whole state machine through Celery. Only `ready` documents are retrievable; `failed` carries a user-safe `error_message`.

**Why `storage_key` instead of a `FileField`:** the storage layer is replaceable (local disk now, S3 later) and downloads are authorized views, not static URLs. The key is a relative path; the storage class resolves it safely.

---

## Phase 2 tables

### `documents_documentchunk`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `document_id` | uuid | FK cascade |
| `workspace_id` | uuid | **denormalized** to filter vectors without joining documents |
| `chunk_index` | int | order within document |
| `content` | text | extracted passage |
| `token_count` | int | conservative estimate for prompt budgeting |
| `page_start`, `page_end` | int | citation fidelity; nullable for text files |
| `char_start`, `char_end` | int | exact offsets into normalized extracted text |
| `embedding` | `vector(384)` | dimension of `BAAI/bge-small-en-v1.5` |
| `embedding_model` | varchar(100) | which model produced the vector |
| `metadata` | jsonb | extractor info |
| `content_tsv` | `tsvector` | **generated column** for hybrid search |
| `created_at`, `updated_at` | timestamptz | |

Constraints and indexes:

- `UNIQUE(document_id, chunk_index)` — no duplicate positions.
- `(workspace)` and `(workspace, document)` — scoped candidate queries.
- HNSW: `USING hnsw (embedding vector_cosine_ops)` with `m=16`, `ef_construction=64`.
- GIN on `content_tsv`.

**Why denormalize `workspace_id`:** vector retrieval filters by workspace on every question. Keeping the column on the chunk avoids a join in the hot path. The FKs still enforce integrity, and ingestion writes the value from the document.

**Why a generated `tsvector`:** PostgreSQL computes and stores it from `content`, so application code cannot forget to update it. The GIN index makes keyword search a normal indexed query.

**Dimension is a schema decision.** `vector(384)` is not universal: OpenAI `text-embedding-3-small` is 1536, `bge-base` is 768. Changing the embedding model requires a new column dimension (or table), a migration, and re-embedding every chunk. `embedding_model` is stored per chunk so mixed/partial states are detectable during that migration.

### `rag_ragquery`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `workspace_id` | uuid | FK cascade, indexed with `-created_at` |
| `user_id` | bigint | FK `SET NULL`; history is per user |
| `question` | text | |
| `answer` | text | final text, including insufficient-evidence messages |
| `status` | varchar(24) | `answered` / `insufficient_evidence` / `failed` |
| `retrieval_mode` | varchar(16) | `hybrid` / `semantic` / `keyword` |
| `model` | varchar(120) | provider-reported model |
| `embedding_model` | varchar(120) | model used for the query vector |
| `latency_ms`, `retrieval_latency_ms`, `generation_latency_ms` | int | nullable |
| `prompt_tokens`, `completion_tokens`, `total_tokens` | int | from provider usage |
| `retrieved_chunk_count` | int | |
| `error_message` | text | safe message on failure |
| `metadata` | jsonb | retrieval ranks/scores, insufficient reason, provider latency |

Failures are stored deliberately. "The provider was rate limited" and "the documents do not contain the answer" are different states; only one should make the user upload more documents.

### `rag_answercitation`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `query_id` | uuid | FK cascade |
| `chunk_id` | uuid | FK `SET NULL` |
| `document_id` | uuid | FK `SET NULL` |
| `marker` | int | `[1]`, `[2]`, … |
| `filename` | varchar(255) | snapshot |
| `chunk_index` | int | snapshot |
| `page_start`, `page_end` | int | snapshot |
| `quote` | text | first 1200 characters of the chunk |
| `rank` | int | retrieval rank |
| `score` | float | similarity or fused RRF score |

Constraint: `UNIQUE(query_id, marker)`.

A citation row is created **only** from markers that survived server-side validation and map to a retrieved chunk. Snapshot fields keep the source readable after a document is deleted; the nullable FKs are for inspection and evaluation.

## Phase 3 tables

### `conversations_conversation`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `workspace_id` | uuid | FK cascade; indexed with owner and `-last_activity_at` |
| `created_by_id` | bigint | FK cascade; conversations are private to this user |
| `title` | varchar(200) | auto-derived from the first question if blank |
| `summary` | text | rolling summary of older turns |
| `summary_seq` | int | last message sequence folded into the summary |
| `message_count` | int | last assigned message sequence |
| `last_activity_at` | datetime | updated on every message |
| `metadata` | jsonb | summary token totals and update time |
| timestamps | datetime | `created_at`, `updated_at` |

The owner is on the conversation, not the workspace. Membership grants source access; it does not grant access to another member's chat history. `(workspace, created_by, -last_activity_at)` makes the sidebar query an index scan.

`message_count` and `summary_seq` are sequence numbers rather than timestamps. Clock ties cannot reorder turns or make a context window ambiguous.

### `conversations_message`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `conversation_id` | uuid | FK cascade |
| `rag_query_id` | uuid | one-to-one, `SET NULL`; assistant messages reuse the RAG record |
| `role` | varchar(12) | `user` / `assistant` |
| `content` | text | question or answer text (including failure text) |
| `seq` | int | per-conversation sequence |
| `status` | varchar(24) | assistant: answered / insufficient_evidence / failed |
| `error_message` | text | safe failure message |
| `metadata` | jsonb | context size, summary presence |
| timestamps | datetime | `created_at`, `updated_at` |

Constraints/indexes: `UNIQUE(conversation_id, seq)` and `(conversation_id, seq)` for ordered reads. Sequence assignment happens under `SELECT ... FOR UPDATE` on the conversation row. The unique constraint is the last line of defense against interleaved threads.

Assistant citations are not duplicated here; they live on the linked `RagQuery`, so usage and provenance have one source of truth.

### `research_documentbrief`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `document_id` | uuid | one-to-one, FK cascade |
| `workspace_id` | uuid | FK cascade, indexed with status |
| `created_by_id` | bigint | FK `SET NULL`; last requester/regenerator |
| `status` | varchar(16) | queued / running / ready / failed |
| `summary` | text | concatenated section summaries |
| `sections` | jsonb | heading, summary, page range, markers |
| `key_findings` | jsonb | text + markers |
| `glossary` | jsonb | term, definition, markers |
| `flashcards` | jsonb | front, back, source/markers |
| `quiz` | jsonb | question, options, answer index, source/markers |
| `citations` | jsonb | evidence snapshots (marker, chunk/document ids, pages, quote) |
| `model` | varchar(120) | provider-reported model |
| `total_tokens` | int | nullable |
| `error_message` | text | safe failure message |
| `metadata` | jsonb | chunks, batches, sampling, evidence count |
| `generated_at` | datetime | nullable |
| timestamps | datetime | `created_at`, `updated_at` |

A brief is one-to-one with a document: regenerating replaces the artifact. Citation snapshots live on the brief so the evidence remains readable even if a document is deleted.

### `research_researchreport`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `workspace_id` | uuid | FK cascade, indexed with status |
| `created_by_id` | bigint | FK `SET NULL`; used for delete authorization |
| `title` | varchar(200) | |
| `focus` | text | optional user focus |
| `document_ids` | jsonb | snapshot of intended sources (not FKs) |
| `status` | varchar(16) | queued / running / ready / failed |
| `sections` | jsonb | the seven named sections |
| `citations` | jsonb | evidence snapshots actually referenced |
| `model` | varchar(120) | |
| `total_tokens` | int | nullable |
| `error_message` | text | |
| `metadata` | jsonb | document count, evidence count, sampling flag |
| `generated_at` | datetime | nullable |
| timestamps | datetime | `created_at`, `updated_at` |

`document_ids` is deliberately JSON rather than a many-to-many table. A report is an immutable artifact of the sources selected at creation time; deleting a document must not delete or rewrite the report. The citation snapshots preserve the evidence trail.

## Phase 4 tables

### `feedback_userfeedback`

One row per `(user, target)`. A second vote updates the row, so contradictory feedback never stacks.

| Column | Type | Constraints |
|---|---|---|
| `id` | uuid | PK |
| `workspace_id` | uuid | FK → `workspaces_workspace`, cascade |
| `user_id` | uuid | FK → `accounts_user`, cascade |
| `rag_query_id` | uuid | FK → `rag_ragquery`, cascade, nullable |
| `message_id` | uuid | FK → `conversations_message`, cascade, nullable |
| `rating` | varchar(16) | `helpful` / `not_helpful` |
| `reason` | varchar(24) | blank or `wrong_answer`, `wrong_citation`, `missing_information`, `other` |
| `comment` | text | blank; never copied into the audit trail |
| `metadata` | jsonb | reserved |
| timestamps | datetime | `created_at`, `updated_at` |

Constraints: unique `(user, rag_query)`, unique `(user, message)`, and `feedback_exactly_one_target` — exactly one of `rag_query_id` / `message_id` is set. Indexed by `(workspace, -created_at)` and `rating`.

### `evaluation_evaluationrun`

An immutable measurement artifact written by the evaluation commands. `dataset_name` is the dataset's human name; the file it came from is inside `config`.

| Column | Type | Constraints |
|---|---|---|
| `id` | uuid | PK |
| `dataset_name` | varchar(200) | |
| `status` | varchar(16) | `running`, `completed`, `failed` |
| `created_by_id` | uuid | FK → `accounts_user`, set null |
| `config` | jsonb | top-k, chunk size/overlap, embedding and chat model, modes |
| `retrieval_metrics` | jsonb | `{mode: {summary, questions}}` |
| `answer_metrics` | jsonb | aggregate plus per-question judge output |
| `per_question` | jsonb | full retrieval/answer trace |
| `error_message` | text | safe message on failure |
| `started_at`, `finished_at` | datetime | nullable |
| timestamps | datetime | `created_at`, `updated_at` |

Indexed by `-created_at` and `status`. The corpus itself is seeded into a temporary workspace with real embeddings and deleted afterwards, so evaluation documents never appear in user workspaces.

## Phase 5 tables

### `agent_agentrun`

One bounded plan → search → collect → report run. Every intermediate artifact is stored so the trace can be audited.

| Column | Type | Constraints |
|---|---|---|
| `id` | uuid | PK |
| `workspace_id` | uuid | FK → `workspaces_workspace`, cascade |
| `created_by_id` | uuid | FK → `accounts_user`, set null |
| `question` | text | |
| `status` | varchar(24) | `queued`, `running`, `ready`, `insufficient_evidence`, `failed` |
| `max_queries` | smallint | effective cap, never above `AGENT_MAX_QUERIES` |
| `plan` | jsonb | `{source: model|fallback, model, reason, raw}` |
| `queries` | jsonb | array of executed search strings |
| `evidence` | jsonb | deduplicated passages with chunk/document ids and scores |
| `answer` | text | validated cited answer or a safe insufficient message |
| `citations` | jsonb | citation snapshots for markers that survived validation |
| `model`, `total_tokens`, `latency_ms` | | provider usage, nullable |
| `error_message` | text | internal reason code or safe message |
| `started_at`, `finished_at` | datetime | nullable |
| timestamps | datetime | `created_at`, `updated_at` |

Indexed by `(workspace, -created_at)` and `status`.

### `audit_auditevent`

Append-only workspace mutation trail. Rows are never updated or deleted by application code.

| Column | Type | Constraints |
|---|---|---|
| `id` | uuid | PK |
| `workspace_id` | uuid | FK → `workspaces_workspace`, set null |
| `workspace_name` | varchar(120) | snapshot so the trail survives workspace deletion |
| `actor_id` | uuid | FK → `accounts_user`, set null |
| `actor_email` | varchar(254) | snapshot |
| `action` | varchar(64) | see API reference |
| `target_type`, `target_id` | varchar(64) | object identifiers only |
| `metadata` | jsonb | small scalar facts (filename, rating, counts) |
| `ip_address` | inet | nullable, first `X-Forwarded-For` hop or remote address |
| timestamps | datetime | `created_at`, `updated_at` |

Indexed by `(workspace, -created_at)` and `action`. The audit writer catches its own failures: auditing must never break the user action it describes.

## Later tables

| Table | Purpose |
|---|---|
| `analytics_usagerecord` | optional per-call cost ledger if a paid provider is used |

`RagQuery` already records prompt/completion tokens and the retrieval/generation latency split, which is what the analytics endpoint aggregates. A separate usage table is only justified when cost accounting needs a different retention policy than query history.

---

## Migrations

```bash
cd backend
uv run python manage.py makemigrations
uv run python manage.py migrate
```

Phase 2 adds the `vector` extension as the first operation of `documents.0002_documentchunk`:

```python
migrations.RunSQL("CREATE EXTENSION IF NOT EXISTS vector;")
```

The extension is already installed in the `pgvector/pgvector:pg17` image; this statement makes the dependency explicit and reproducible on a fresh database.

Generated columns and HNSW indexes are PostgreSQL-specific. The test suite creates the same schema in `test_knowledgeos`, so migrations are exercised on every run rather than only against the developer database. CI runs `makemigrations --check` to reject model changes without a committed migration.

Phase 4/5 migrations: `feedback.0001_initial`, `evaluation.0001_initial`, `agent.0001_initial`, and `audit.0001_initial` + `audit.0002_alter_auditevent_action`.

## Reset (development only)

```bash
docker compose down -v   # deletes knowledgeos_pgdata and knowledgeos_redisdata
docker compose up -d
cd backend && uv run python manage.py migrate
```

This deletes **only** the isolated KnowledgeOS volumes. Existing local databases and other Compose projects are untouched.
