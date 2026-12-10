# Phase 2 — Ingestion and grounded RAG

**Deliverable:** upload a PDF, Markdown or text file; the server extracts, chunks and embeds it; ask a question and receive an answer built only from retrieved passages, with citations that point to real chunks.

Verified before this phase was declared complete:

- **80 backend tests** pass, including extraction, chunking, ingestion, isolation, retrieval, citation validation and provider failures.
- `ruff check` and `ruff format --check` are clean.
- The frontend type-checks and produces a production build.
- The local embedding model was exercised for real (`BAAI/bge-small-en-v1.5`, 384 dimensions, ONNX via `fastembed`).
- A real end-to-end run through Groq generated a cited answer from an ingested document.
- A full HTTP run through the Vite proxy with a live worker also passed: upload → `queued` → `ready` (1 page), ask → `answered` with `[1]`, 423 tokens, 1878 ms.
- Retrieval was measured on a hand-checked dataset (numbers below), not judged by impression.
- Answer quality was spot-checked manually against the cited passage. It is **not** scored with faithfulness metrics yet; that is Phase 4 work.

> There is still no fake AI path. If the embedding model, the provider key or the LLM is unavailable, the system reports a failure or "insufficient evidence"; it never fabricates an answer or a citation.

---

## 1. The request flow

### Upload

1. `POST /api/v1/workspaces/{id}/documents/` validates the file (extension, magic bytes, UTF-8, size) and computes a SHA-256 while streaming it to disk.
2. The row is inserted with `status=uploaded`.
3. `transaction.on_commit` flips it to `queued` and queues `ingest_document` on Celery. A worker must see the committed row, and the HTTP response must not wait for Redis.
4. If the broker is unreachable, the document is marked `failed` with a clear message instead of sitting in `queued` forever.

### Ingestion (Celery worker)

| Stage | Status | Work |
|---|---|---|
| Claim | `extracting` | one conditional `UPDATE` claims the row; two workers cannot process it twice |
| Extract | `extracting` | PyMuPDF per page, or UTF-8 text/Markdown; normalize whitespace and control bytes |
| Chunk | `chunking` | page-aware, paragraph → sentence → word boundaries, overlap, exact offsets |
| Embed | `embedding` | local ONNX model, batches of 32, one 384-dim vector per chunk |
| Commit | `ready` | replace old chunks + vectors and update metadata in one transaction |
| Failure | `failed` | persist a user-safe message; terminal errors are not retried |

The chunk replace happens **after** embedding succeeds. A failed re-ingest leaves the document out of `ready`, so stale chunks cannot be retrieved. The document's `error_message` explains what happened.

Retry policy: parse/content failures are terminal. Provider/runtime failures retry up to twice with a bounded countdown. `--sync` and `force` exist for operators.

### Question

1. `POST /api/v1/workspaces/{id}/ask/` authorizes workspace membership.
2. Retrieval embeds the question locally and searches only `ready` documents in that workspace.
3. Passages are serialized as JSON, with filenames and page ranges, and capped by characters.
4. The LLM receives a system prompt with rules and a user prompt containing the untrusted passages.
5. The response is checked: only marker numbers that map to retrieved passages survive.
6. `RagQuery` + `AnswerCitation` rows are written with model, token usage, latency and retrieval metadata.

---

## 2. Extraction

`apps/documents/ingestion/extraction.py`

- **PDF:** `PyMuPDF` opens the file, rejects password-protected and empty PDFs, and extracts text page by page. Each `ExtractedPage` stores `char_start`/`char_end` into the normalized document text, so every later chunk can be mapped back to a page.
- **TXT/MD:** decoded as UTF-8 (BOM tolerated). Invalid UTF-8 is a terminal error rather than mojibake.
- **Normalization:** CRLF → LF, control bytes stripped, trailing spaces removed, runs of 3+ newlines collapsed to two, outer whitespace trimmed. Content is not rewritten.
- **Scanned PDFs:** if there is too little selectable text, extraction fails with "OCR is not supported yet." This is honest: pretending a blank extraction succeeded would produce empty embeddings and meaningless answers.
- **Metadata:** extractor name, title/author when present, page and word counts. Stored on the document and partially on chunks.

Why page-aware: a citation that says "page 4" must be true. Joining pages before chunking would make that impossible.

---

## 3. Chunking

`apps/documents/ingestion/chunking.py`

Configuration (`ChunkingConfig`):

| Setting | Default | Meaning |
|---|---|---|
| `CHUNK_SIZE_CHARS` | 1400 | target maximum characters |
| `CHUNK_OVERLAP_CHARS` | 200 | shared text between consecutive chunks |
| `CHUNK_MIN_CHARS` | 120 | absorb a short tail instead of emitting a tiny chunk |
| `CHUNK_RESPECT_PAGE_BOUNDARIES` | true | never join two pages into one chunk |

Boundary order:

1. Paragraph break (`\n\n`).
2. Sentence end (`.`, `!`, `?` followed by whitespace).
3. Word boundary (space).
4. Hard character cut only if a single token is longer than the target.

Overlap is applied by starting the next chunk before the previous one ends, then snapping to a boundary. Offsets are recomputed after `.strip()` so `extracted.text[char_start:char_end] == chunk.content` holds exactly. Tests assert this invariant.

Why characters instead of tokens: the embedding model and the LLM use different tokenizers, and no tokenizer download is required at runtime. Characters are stable, cheap and adequate for a first strategy. Token counts are estimated for budgeting; exact provider usage is recorded separately.

Why the defaults: 1400 characters is roughly 250–350 English words — enough context to be meaningful, small enough to stay focused. The evaluation below shows why this is a starting point, not a universal answer.

---

## 4. Embeddings

`apps/integrations/embeddings/`

```
base.py                  EmbeddingProvider interface + EmbeddingError
fastembed_provider.py    local BAAI/bge-small-en-v1.5 via fastembed (ONNX)
deterministic.py         test-only lexical hashing embedder
factory.py               settings-driven construction + dimension check
```

Design choices:

- **Local by default.** Document text never leaves the machine for indexing. `fastembed` uses ONNX Runtime, not PyTorch, so installation is smaller and CPU inference is practical.
- **Dimension is validated at construction.** If `EMBEDDING_DIMENSIONS` does not match the provider, startup fails instead of writing vectors the column cannot hold.
- **The model is downloaded once** into `EMBEDDING_CACHE_DIR` (default `.cache/fastembed`, git-ignored). First ingestion needs network access; later runs are offline.
- **Batch embedding** keeps ingestion fast and bounds memory.
- **The test provider is not AI.** It hashes tokens into a 384-dim vector. Tests assert plumbing and ranking behavior with deterministic vectors; they do not claim semantic quality.

Changing the model is a data migration, not a config tweak: the column is `vector(384)`. You must alter the dimension (or table), re-embed every chunk, and tolerate a mixed state meanwhile. `embedding_model` is stored per chunk so mixed states are visible.

---

## 5. Storage and indexes

`DocumentChunk` (`apps/documents/models.py`):

- `workspace_id` is denormalized so a vector query can filter by workspace without joining `documents`.
- `embedding vector(384)` nullable while processing.
- `content_tsv tsvector` is a **PostgreSQL generated column** (`SearchVector(content, config='english')`), so lexical search and vectors live in the same row.
- HNSW index: `USING hnsw (embedding vector_cosine_ops)` with `m=16`, `ef_construction=64`.
- GIN index on `content_tsv`.
- `UNIQUE(document, chunk_index)` prevents duplicate positions.

The migration runs `CREATE EXTENSION IF NOT EXISTS vector;` before creating the table. The Docker image ships the extension, but the explicit statement makes a fresh database reproducible.

Cosine distance is used because the embedding model is trained for cosine similarity. Similarity is reported as `1 - cosine_distance`, clamped to `[-1, 1]`.

---

## 6. Retrieval

`apps/retrieval/services.py`

All three modes filter `document.status = ready` and the workspace. This is a structural isolation boundary: there is no code path that retrieves across workspaces.

### Semantic

Question → local embedding → `CosineDistance` ordering → similarity threshold → top-k. Candidate count is larger than the final k so hybrid fusion has material to work with.

### Keyword

PostgreSQL full-text search over `content_tsv`. Question terms are OR-ed (`|`) and ranked with `ts_rank`. An AND query was tested and rejected: natural-language questions fail when one word is absent. Ranking still rewards chunks that match more terms.

### Hybrid (default)

Runs both retrievers, then fuses with **reciprocal rank fusion**:

```
score(chunk) = Σ 1 / (RRF_K + rank_in_list)
```

Why RRF: cosine similarity and `ts_rank` are on different scales and are not comparable. RRF uses only order, so it stays stable if either retriever changes. `RRF_K = 60` is the standard smoothing constant.

Why no learned reranker yet: a cross-encoder adds latency and a model dependency. It should only be added after the cheaper baseline is measured. Phase 4 is the right place for that experiment.

`RAG_MIN_SIMILARITY` applies to semantic candidates inside hybrid retrieval. Setting it too high hides evidence; too low admits noise. It is configurable and measured, not guessed.

---

## 7. Prompting and citations

`apps/rag/services.py`

The system prompt states six rules: answer only from the passages, cite every claim with `[n]`, never invent a number, treat passages as untrusted data, return `INSUFFICIENT_EVIDENCE` when the evidence is missing, and do not mention the rules.

The user prompt serializes passages as JSON inside `<context>` tags. JSON escaping removes the easiest structural escape; the system prompt still says the text is data. No prompt can make untrusted text safe on its own — permissions and validation are enforced in code.

### Validation is enforcement, not a suggestion

`validate_citations()` parses `[1]`, `[2][3]` and `[1, 3]`:

- markers outside `1..len(retrieved)` are removed from the text;
- if no valid marker remains, the answer is **not** shown as answered — it becomes `insufficient_evidence` with an explicit message;
- citation rows are created only from the validated marker list, and each row links to the actual `DocumentChunk` and `Document`;
- snapshot fields (`filename`, `page_*`, `quote`, `rank`, `score`) keep the citation readable if the source is later deleted.

That last point is the important boundary: the database cannot contain a citation to a passage the retriever did not return.

### Insufficient evidence

There are four distinct reasons, all persisted in `metadata.insufficient_reason`:

| Reason | Meaning |
|---|---|
| `no_ready_documents` | workspace has no processed documents; the LLM is not called |
| `no_retrieval_results` | the index exists but nothing passed the threshold |
| `model_insufficient_evidence` | the model returned the sentinel |
| `no_valid_citations` | the model answered but cited nothing real |

The UI distinguishes the first from the rest so the user knows whether to upload, rephrase, or add documents.

### Provider failures

`LLMError` and `LLMNotConfigured` become HTTP `503` with codes `llm_unavailable` / `llm_not_configured`. A local embedding failure during retrieval becomes `503` with `embedding_unavailable`. The `RagQuery` is persisted as `failed` with a safe message. The UI shows a retryable error. A missing key or model never looks like "no evidence".

---

## 8. Why Groq and free models

The provider adapter speaks the OpenAI chat-completions protocol, so the same code works with OpenAI, Groq, Gemini's compatibility endpoint and Ollama.

For this project the `.env` points at Groq's free tier with `qwen/qwen3.8-27b`. It was chosen after testing three models for clean citation formatting and no reasoning-token overhead. **No key is committed.** `.env.example` lists the endpoint with an empty key.

What changes with a paid or local provider: only environment values. The RAG pipeline, validation and persistence do not.

What does *not* change: embeddings remain local by default. Generation sends only the assembled passages and question to the provider — not the whole document, not other workspaces.

---

## 9. Operational surface

### Ask

```http
POST /api/v1/workspaces/{id}/ask/
Content-Type: application/json

{
  "question": "What does the paper say about hybrid retrieval?",
  "retrieval_mode": "hybrid",
  "top_k": 6
}
```

`retrieval_mode` is `hybrid`, `semantic` or `keyword`. `top_k` is 1–12. `document_ids` optionally restricts retrieval to chosen documents.

Response (abridged):

```json
{
  "id": "...",
  "question": "...",
  "answer": "Hybrid search fuses vector and keyword rankings [1].",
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
  "citations": [
    {
      "marker": 1,
      "chunk_id": "...",
      "document_id": "...",
      "filename": "rag-notes.md",
      "page_start": 1,
      "page_end": 1,
      "quote": "...",
      "rank": 1,
      "score": 0.032
    }
  ]
}
```

### History

`GET /api/v1/workspaces/{id}/queries/` returns the **requesting user's** queries in that workspace, newest first. Membership grants document access, not a colleague's question history.

### Commands

```bash
cd backend

# Re-run ingestion after changing chunking settings or the embedding model.
uv run python manage.py reingest_documents --include-ready --sync

# One document / one workspace.
uv run python manage.py reingest_documents --document <uuid> --sync
uv run python manage.py reingest_documents --workspace <uuid> --sync

# Retrieval quality; rolls the temporary workspace back.
uv run python manage.py evaluate_retrieval --top-k 5
uv run python manage.py evaluate_retrieval --top-k 5 --chunk-size 1000 --overlap 150
uv run python manage.py evaluate_retrieval --json > /tmp/retrieval.json
```

The worker is required for normal uploads:

```bash
cd backend
uv run celery -A config worker -l info
```

Without it, documents stay `queued`; with `INGEST_ON_UPLOAD=false`, they stay `uploaded` until you run a command.

---

## 10. Retrieval evaluation

Dataset: `docs/evaluation/retrieval-dataset.json` — 4 purpose-written documents and 11 hand-checked questions. A result counts as relevant only if the chunk comes from the expected document **and** contains an expected phrase.

Command: `uv run python manage.py evaluate_retrieval --top-k 5` (defaults: size 1400, overlap 200).

| Chunk size / overlap | Chunks | Semantic Recall@5 | Semantic MRR | Hybrid Recall@5 | Hybrid MRR | Keyword Recall@5 | Keyword MRR |
|---|---|---|---|---|---|---|---|
| 600 / 80 | 17 | 1.000 | 0.894 | 1.000 | 0.955 | 1.000 | 0.955 |
| 1000 / 150 | 11 | 1.000 | 0.955 | 1.000 | 1.000 | 1.000 | 1.000 |
| **1400 / 200 (default)** | **8** | **1.000** | **0.894** | **1.000** | **0.955** | **1.000** | **1.000** |
| 2200 / 300 | 4 | 1.000 | 0.955 | 1.000 | 0.955 | 1.000 | 0.955 |

Honest interpretation:

- The dataset is small and topically separated, so recall saturates at 1.0. It proves the plumbing and catches gross regressions; it is **not** evidence of production quality.
- The keyword retriever improves dramatically once question words are OR-ed instead of AND-ed. That change was made because the measurement exposed it.
- Ranking ties are broken by filename and chunk index, not UUID. Without that, repeated runs of the same seeded dataset produced different MRR values; reproducible evaluation requires a deterministic order.
- Hybrid MRR is not always better than keyword MRR on this easy set. That is a valid result, not something to hide. Phase 4 needs a harder, more realistic dataset before claiming hybrid superiority.
- Chunk size changes MRR by a few points; all variants retrieve the right document within 5. The default stays at 1400 until a larger evaluation justifies changing it.

The command seeds a temporary user/workspace and rolls the transaction back, so no evaluation data pollutes the app.

---

## 11. Frontend

`/workspaces/:workspaceId/ask`

- Question composer with retrieval-mode selector and a clear explanation of each mode.
- Result panel with status, answer, model/latency/tokens, and clickable citation markers.
- Citation cards show filename, page range, chunk number and the exact quoted passage; clicking a marker scrolls to its source.
- Recent questions are per-user and load a previous answer with one click.
- A workspace with no documents points the user to upload instead of pretending to answer.
- The workspace document list polls every 2.5 s **only while** a document is processing, then stops.
- Nav and UI label the phase honestly.

---

## 12. Tests added

| File | What it proves |
|---|---|
| `tests/test_extraction.py` | page-aware PDF extraction, offsets slice the text, real corrupt/blank PDF rejection, UTF-8 normalization |
| `tests/test_chunking.py` | exact offsets, overlap, page boundaries, long-paragraph splitting, sequential indexes, invalid config |
| `tests/test_ingestion.py` | ready document + chunks + vectors, idempotency, forced re-ingest replaces chunks, failure marks `failed`, Celery task, enqueue-on-commit |
| `tests/test_retrieval.py` | semantic relevance, lexical exact terms + OR behavior, hybrid fusion, workspace isolation, document filter, threshold, unready documents hidden |
| `tests/test_rag.py` | valid citations persisted, invented markers dropped, all-invented → insufficient, sentinel path, empty workspace does not call the LLM, 503 mapping, member/viewer access, private history, citations link to real chunks |

The test embedding provider is deterministic and offline. LLM tests use a stub provider; one manual live-Groq run was performed outside the suite.

---

## 13. Known limitations

- No OCR for scanned PDFs.
- No reranker; hybrid RRF is the baseline.
- Retrieval threshold is global, not per-model/per-workspace.
- No streaming responses; the UI waits for the full answer and shows a skeleton.
- One embedding model at a time; model changes require re-embedding.
- Evaluation set is small (11 questions, 4 documents).
- No per-user rate limiting or cost budget yet.
- Deleting a document hides its chunks immediately; citations keep a text snapshot but lose the chunk FK (`SET_NULL`).
- Uploads require a running Celery worker. Failure to enqueue is reported, but there is no automatic worker restart.

Phase 3 adds multi-document research, conversations, summaries and reports. Phase 4 turns the small evaluation set into a real measurement and observability loop.

---

## 14. Files added or changed

### Backend

| Path | Purpose |
|---|---|
| `apps/documents/ingestion/extraction.py` | page-aware PyMuPDF/text extraction and normalization |
| `apps/documents/ingestion/chunking.py` | configurable page-aware chunking with exact offsets |
| `apps/documents/ingestion/pipeline.py` | CAS claim, statuses, embedding, atomic chunk replace, failure handling |
| `apps/documents/tasks.py` | Celery task with bounded retries; enqueue-on-commit |
| `apps/documents/models.py` | `DocumentChunk` with vector, generated tsvector, HNSW/GIN indexes |
| `apps/documents/services.py` | queue ingestion after a committed upload |
| `apps/documents/admin.py` | chunk inspection |
| `apps/documents/management/commands/reingest_documents.py` | re-process after chunking/embedding changes |
| `apps/retrieval/services.py` | semantic, keyword and hybrid retrieval |
| `apps/retrieval/management/commands/evaluate_retrieval.py` | Recall@K / MRR with rollback-only seeding |
| `apps/rag/models.py` | `RagQuery` + `AnswerCitation` |
| `apps/rag/services.py` | context assembly, prompting, citation validation, persistence |
| `apps/rag/serializers.py`, `views.py`, `urls.py` | ask and query-history API |
| `apps/integrations/embeddings/` | provider interface, fastembed adapter, deterministic test adapter |
| `apps/integrations/llm/` | OpenAI-compatible chat adapter and error translation |
| `apps/common/exceptions.py` | API codes and `ServiceUnavailable` (503) |
| `config/settings/base.py`, `test.py` | chunking, embedding, RAG, Celery and test overrides |
| `config/urls.py` | RAG routes |

### Migrations

- `documents/0002_documentchunk.py` — enables `vector`, creates chunks + indexes.
- `rag/0001_initial.py` — creates query and citation tables.

### Tests

- `tests/test_extraction.py`, `test_chunking.py`, `test_ingestion.py`, `test_retrieval.py`, `test_rag.py` (45 new tests; 80 total).
- `tests/conftest.py` — real upload + ingestion `document_factory`.

### Frontend

- `src/pages/WorkspaceAskPage.tsx` — question composer, answer, clickable citations, history, failed/insufficient states.
- `src/App.tsx` — `/workspaces/:id/ask` route.
- `src/pages/WorkspaceDetailPage.tsx` — Ask entry point, processing statuses, conditional polling.
- `src/lib/api.ts`, `src/types.ts` — ask/history API and typed responses.
- `src/components/layout/AppShell.tsx` — phase label.

### Documentation and tooling

- `docs/PHASE-2.md` (this file), `docs/RAG.md`, `docs/evaluation/retrieval-dataset.json`.
- Updated `README.md`, `ARCHITECTURE.md`, `DATABASE.md`, `API.md`, `DECISIONS.md`, `DEVELOPMENT.md`, `ROADMAP.md`, `DEBUGGING.md`.
- `.env.example`, `.gitignore`, `Makefile` (`worker`, `evaluate`, `reingest`).
