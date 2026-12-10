# Architecture decision records

Short records of decisions that shape the project. Format: context → decision → consequences.

---

## ADR-001 — Modular monolith, not microservices

**Context:** A solo-built portfolio system with a small domain, one database and one deployment target.

**Decision:** One Django project with app-level modules (`accounts`, `workspaces`, `documents`, plus future `ingestion`, `retrieval`, `rag`). One React SPA.

**Consequences:** Transactions are simple, refactoring is cheap, and the whole system runs locally. Boundaries are enforced by convention (views → services → selectors), not network calls. Splitting later is possible if a real scaling need appears.

---

## ADR-002 — Django + DRF for the API, React SPA for the UI

**Context:** The author is a Django backend developer moving into applied AI. The UI must feel like a modern SaaS product.

**Decision:** Django/DRF serves `/api/v1`; React + TypeScript + Vite renders the client. No server-side templates for the app shell.

**Consequences:** Clear separation and a realistic frontend. Two dev processes, so Vite proxies `/api` to keep cookies same-origin. Django admin remains available for operations.

---

## ADR-003 — Email is the only user identifier

**Context:** Django's default `User` has both `username` and `email`, which creates ambiguity in login, invitations and display.

**Decision:** `username = None`, `USERNAME_FIELD = "email"`, custom manager, case-insensitive uniqueness.

**Consequences:** One canonical identifier. Existing Django auth machinery still works. The `createsuperuser` command prompts for email.

---

## ADR-004 — Session cookies + CSRF instead of JWT

**Context:** Same-origin SPA; no third-party API consumers yet.

**Decision:** Django session authentication with `HttpOnly` session cookie and a JS-readable CSRF cookie echoed in `X-CSRFToken`.

**Consequences:** No token storage in JavaScript, no refresh rotation, logout is server-side. DRF's 401→403 rewrite under session auth is handled with a dedicated `InvalidCredentials` exception. JWT can be added later for public API access.

---

## ADR-005 — UUID primary keys for domain entities

**Context:** Document storage paths need an id before insert; ids appear in URLs.

**Decision:** `UUIDField` PKs for `Workspace`, `WorkspaceMembership`, `Document` and future domain tables. Auth tables keep Django's bigint ids.

**Consequences:** No enumeration of sequential ids, ids can be generated client-side of the DB, storage layout is stable. Slightly larger indexes; acceptable at this scale.

---

## ADR-006 — Membership table from day one

**Context:** Phase 1 UI is single-owner, but collaborative workspaces are a stated goal.

**Decision:** Every workspace access goes through `WorkspaceMembership`; the creator gets an `owner` row atomically. Roles: owner/editor/viewer.

**Consequences:** All queries are already collaboration-ready. Adding invites later is an insert, not a schema migration plus query rewrite. One extra join on every workspace read, indexed by `(user, workspace)`.

---

## ADR-007 — Dedicated Docker infrastructure on non-conflicting ports

**Context:** The machine already runs PostgreSQL on 5432–5435 and Redis on 6379–6381, plus other Compose projects.

**Decision:** Compose project `knowledgeos` with PostgreSQL 17 + pgvector on `127.0.0.1:5436` and Redis 7 on `127.0.0.1:6382`, named volumes.

**Consequences:** Existing databases and containers are untouched. Teardown (`down -v`) only affects KnowledgeOS. Ports are documented in `.env.example`, `docker-compose.yml` and the README.

---

## ADR-008 — Local embeddings, provider-agnostic generation

**Context:** Cost, privacy and portability. Document text is potentially sensitive; embeddings are the highest-volume AI operation. A paid API is also a hard constraint for this project.

**Decision:** Embeddings run locally with `BAAI/bge-small-en-v1.5` (384-dim) through `fastembed` (ONNX, no PyTorch). Generation uses any OpenAI-compatible chat endpoint; the development `.env` points at Groq's free tier with `qwen/qwen3.8-27b`.

**Consequences:** No per-token embedding cost and no document text sent to a third party for indexing. CPU ingestion is slower (no GPU on this machine). The `vector(384)` dimension is tied to the model; switching requires a migration and re-embedding. Generation sends only the assembled passages and question. The provider adapter contains OpenAI/Groq/Gemini/Ollama compatibility and error translation.

---

## ADR-009 — No LangChain / orchestration framework initially

**Context:** RAG is a sequence of understandable steps: retrieve, build prompt, call model, validate citations.

**Decision:** Implement the pipeline directly in `retrieval/` and `rag/` with small provider adapters.

**Consequences:** Every stage is visible, testable and debuggable. No hidden prompt templates or retriever abstractions. A framework can be introduced later only if a concrete limitation justifies it.

---

## ADR-010 — Hard delete with explicit file cleanup

**Context:** Users expect "delete" to delete. Soft delete complicates every query and storage lifecycle.

**Decision:** Workspace/document deletion is a hard delete. Because files live outside the database, services collect storage keys and delete files explicitly; workspace deletion cascades rows and then removes files.

**Consequences:** No orphaned rows, no hidden storage growth. Deletion is irreversible, which the UI communicates with a confirmation dialog. A future "trash" feature would require a deliberate schema change.

---

## ADR-011 — Filename filter for the library, content retrieval for answers

**Context:** Content search requires extracted text, which does not exist until ingestion. Two different user intents are involved: finding a file by name, and finding evidence inside files.

**Decision:** The document-library filter searches `original_filename` only. Question answering uses separate semantic, keyword and hybrid retrieval over `DocumentChunk`.

**Consequences:** The library stays fast and predictable. The Ask page exposes real content search with citations. The two features do not pretend to be the same thing.

---

## ADR-012 — Celery for ingestion, synchronous RAG for questions

**Context:** Ingestion is CPU-heavy (extraction, chunking, local embeddings) and must not block an HTTP request. A question needs an answer in the request/response cycle for the current UI.

**Decision:** Uploads queue `ingest_document` on Celery with bounded retries and `transaction.on_commit`. RAG runs synchronously in the ask endpoint, with explicit latency measurement and a 503 on provider failure.

**Consequences:** Uploads return immediately and show per-stage status. Questions have a simple request lifecycle and honest errors. A long generation can hit the proxy/client timeout; streaming is still not implemented and is listed as a limitation. A broker failure marks the document failed rather than leaving a silent queue state.

---

## ADR-013 — Tailwind v4 with semantic design tokens, no component library runtime

**Context:** The UI must look professional and support dark mode without a heavy dependency.

**Decision:** Tailwind v4 with CSS variables (`--surface`, `--border`, `--primary`, …) mapped through `@theme inline`, plus hand-built primitives (Button, Input, Modal, Card, Badge, …).

**Consequences:** Full control over spacing/typography, small bundle (≈111 kB gzipped JS), consistent theming. More UI code to maintain than a component kit, but no version lock-in or runtime styling cost.

---

## ADR-014 — Tests assert security properties, not just happy paths

**Context:** Multi-tenant systems fail at the boundaries: isolation, roles, upload validation, CSRF.

**Decision:** Every phase ships tests for cross-user access, role restrictions, invalid input and cleanup side effects. A live smoke script exercises the full HTTP flow through the proxy.

**Consequences:** Regressions in access control fail CI immediately. Tests use `force_authenticate` for API tests plus one real session/CSRF test to cover the browser contract.

---

## ADR-015 — pgvector in the primary database, not a separate vector store

**Context:** The corpus is workspace-scoped relational data, and every retrieval query already filters by workspace and document status. A separate vector database would add a second source of truth, a synchronization problem and another service.

**Decision:** Store embeddings in `DocumentChunk.embedding vector(384)`, index with HNSW cosine, and keep the generated `tsvector` in the same row.

**Consequences:** One transaction covers chunks, vectors and document status. Workspace isolation and readiness filters are ordinary SQL. Scaling beyond a single PostgreSQL instance is a later, measurable problem, not a speculative architecture.

---

## ADR-016 — Reciprocal rank fusion instead of score addition

**Context:** Cosine similarity and PostgreSQL `ts_rank` are on different scales. Adding or averaging them lets one retriever dominate for reasons unrelated to relevance.

**Decision:** Fuse semantic and keyword rankings with RRF: `Σ 1 / (60 + rank)`.

**Consequences:** Fusion is stable when either retriever or its score distribution changes. RRF ignores score magnitudes and is not a learned reranker; a cross-encoder is deferred until the baseline is measured on a harder dataset. The evaluation command exists so that claim can be checked.

---

## ADR-017 — Citations are validated server-side and must reference retrieved chunks

**Context:** Prompt instructions reduce invented citations but do not enforce anything. A model can output `[42]` when only four passages were provided.

**Decision:** Parse citation markers after generation, drop numbers outside the retrieved range, and create `AnswerCitation` rows only from surviving markers. If none survive, return `insufficient_evidence` instead of an uncited answer.

**Consequences:** The database cannot contain a citation to a passage that was not retrieved. A good but uncited answer is rejected, which is a deliberate precision/recall trade-off. Validation proves provenance, not that the citation supports the sentence; Phase 4 adds a judge-based faithfulness measurement, with its limits documented.

---

## ADR-018 — Character chunking with page-aware boundaries

**Context:** Token-perfect chunking needs a tokenizer that may download data at runtime and differs between the embedding model and the LLM. Page fidelity matters for citations.

**Decision:** Chunk by characters with configurable size/overlap, break at paragraph → sentence → word boundaries, and keep each chunk inside one page by default. Store exact character offsets.

**Consequences:** No tokenizer dependency, stable behavior and honest page citations. Character counts are a proxy for model tokens; exact usage comes from the provider response. The evaluation command showed the default is reasonable on the small set, but chunk size remains a measured parameter, not a permanent truth.

---

## ADR-019 — Test embeddings are deterministic and offline; quality claims use the real model

**Context:** The unit suite must not download a model, call a paid API or depend on network access. But a fake embedder cannot support claims about semantic quality.

**Decision:** Tests use a lexical hashing provider with the same 384 dimensions and interface. The real `fastembed` model is exercised manually and by the evaluation command; LLM tests use a stub provider, with one manual live run.

**Consequences:** CI is fast and deterministic, and the tests verify plumbing, isolation, citation logic and failure paths. They do not claim retrieval quality. Any quality statement must come from the real model on a documented dataset.

---

## ADR-020 — Conversations are private to their creator, even inside a shared workspace

**Context:** A workspace shares sources. It does not necessarily share every user's exploratory questions. Treating chats as workspace data would leak drafts, hypotheses and mistakes to every member.

**Decision:** `Conversation` carries `created_by`, and every conversation/message query filters by the requesting user. Other members receive `404`, not `403`, so the existence of a chat is not disclosed. Briefs and reports remain workspace-shared because they are reviewed artifacts.

**Consequences:** Collaboration on a specific thread is not possible yet. That is a deliberate privacy default; sharing can be added later as an explicit grant rather than an implicit one.

---

## ADR-021 — Chat context is a rolling summary plus a bounded recent window

**Context:** Sending the whole transcript grows cost and latency without bound, dilutes the current question, and increases the surface for stale instructions. Truncating to the last N turns loses earlier decisions.

**Decision:** Build context from `summary` (older turns) plus messages after `summary_seq`, capped by both `CONVERSATION_CONTEXT_MESSAGES` and `CONVERSATION_CONTEXT_CHARS`. Fold older messages into the summary asynchronously in bounded batches. Rewrite follow-ups into standalone retrieval queries; answer the original question.

**Consequences:** Prompt size is predictable and testable. Summaries are lossy and best-effort; a failed summary keeps the previous one and does not block chat. Follow-up rewriting is also best-effort: a failure means weaker retrieval, never a fabricated source.

---

## ADR-022 — Long documents are processed with bounded map batches and even sampling

**Context:** A full PDF or a multi-document report exceeds a reliable single-call context. Reading only the first pages silently biases the artifact toward the introduction. One oversized call also makes a rate limit destroy all work.

**Decision:** Group chunks into `RESEARCH_BATCH_CHARS` batches, cap map calls at `RESEARCH_MAX_BATCHES_PER_DOCUMENT`, and when the cap is exceeded sample batches evenly across the document. Record `sampled` and the real batch count in metadata.

**Consequences:** Each call is small, independently validated and retryable. Coverage is broad but not complete: localized details can be missed, and the limitation is visible to the user instead of hidden. Tuning the cap trades cost against coverage.

---

## ADR-023 — Research output is an immutable cited artifact with a global evidence index

**Context:** Brief and report prose is assembled from several model calls, each with its own local numbering. A report must not cite `[2]` from a document whose passages were numbered differently in another call. Regenerating in place would also silently rewrite an artifact someone may have reviewed.

**Decision:** Remap every local marker through one `EvidenceIndex` before persisting. Store the final citation snapshots on the artifact. A brief is one-to-one with a document and regeneration explicitly replaces it; reports are create-only, and replacing one means creating a new report.

**Consequences:** Prose and sources share one numbering scheme, and the UI can only link to passages that were actually sent. Reports survive deletion of their source documents because `document_ids` is a snapshot. Storage grows with artifacts, and stale reports are possible; both are preferable to mutating evidence silently.

---

## ADR-024 — Evaluation is a stored artifact, not a printed number

**Context:** A metric that exists only in a README cannot be reproduced, compared or audited. Re-running a command later with different settings silently changes the meaning of "the score".

**Decision:** Every `evaluate_quality` / `evaluate_retrieval` run writes an immutable `EvaluationRun` with the dataset name, configuration snapshot, per-mode retrieval metrics, per-question traces and judge output. Documentation quotes a run id, not an unnamed score. The API is staff-only.

**Consequences:** Reported numbers can be traced to a row and a configuration. Runs accumulate and are never edited; a bad run is marked failed, not overwritten. The dataset is a small regression smoke set, and the docs say so rather than presenting it as a benchmark.

---

## ADR-025 — Relevance is document + phrase, and the judge is a second opinion

**Context:** The smoke corpus has one-sentence answers and multiple relevant chunks. Exact chunk ids would overfit to one chunking configuration; a model judge alone would hide retrieval failures.

**Decision:** Retrieval relevance requires the expected document and at least one expected phrase. Precision/Recall/MRR/hit rate are deterministic. Answer quality uses an LLM judge with stored raw scores and explicit limitations.

**Consequences:** Retrieval metrics survive chunk-size changes and can be recomputed without a provider. The judge shares the generator's provider and blind spots, and its scores are not ground truth; the UI and docs say this. Completeness is only meaningful when the dataset supplies `expected_answer`.

---

## ADR-026 — Feedback is an upsert with exactly one target

**Context:** Users change their mind, and one answer can be the target of both a query record and a chat message. Allowing multiple contradictory rows makes "the rating" ambiguous.

**Decision:** `UserFeedback` has nullable `rag_query` and `message` FKs, a check constraint for exactly one, and unique constraints per `(user, target)`. The service updates the existing row. A helpful vote clears the reason.

**Consequences:** Aggregates count one judgement per user and answer. The API can expose `my_feedback` cheaply. Comments are user input and are never copied into the audit metadata.

---

## ADR-027 — Observability is an aggregation, not an event pipeline

**Context:** The system already stores every `RagQuery`, citation, feedback row and generation status. A separate metrics store would add a second source of truth and a consistency problem for a small application.

**Decision:** `apps/common/analytics.py` computes the workspace dashboard and analytics on demand from those tables, scoped by membership. Supported windows are 7/30/90 days; unsupported values fall back to 30. Percentiles use linear interpolation over stored samples.

**Consequences:** Numbers always match the operational tables and cannot drift. On a very large workspace the queries would need materialized aggregates; at this scale, correctness and simplicity win. Empty windows return zeros or `null`, never synthetic data.

---

## ADR-028 — The agent loop is fixed and bounded

**Context:** "Autonomous agent" demos often hide an unbounded tool loop that can burn tokens, wander across permissions, or keep retrying after failure. This project needs a defensible cost and latency ceiling.

**Decision:** The agent is a fixed pipeline: one plan call, up to `AGENT_MAX_QUERIES` server-executed searches, deduplicated evidence capped by `AGENT_MAX_EVIDENCE`, one synthesis call. Malformed plans fall back to the original question. Citations are validated against the evidence actually sent. Runs execute in Celery and persist every intermediate artifact.

**Consequences:** Cost is known in advance (at most two provider calls), and every run is reviewable. The agent cannot explore adaptively or call arbitrary tools; that is a deliberate trade for safety and predictability. Insufficient evidence is a successful outcome, not an error.

---

## ADR-029 — Audit events are identifiers, not content

**Context:** An audit log is useful for reconstructing who changed what, but copying document text or chat content into it creates a second sensitive data store with different access rules.

**Decision:** `AuditEvent` stores workspace/actor snapshots, action names, target ids, small scalar metadata and client IP. It never stores document text, chat content, feedback comments or credentials. The writer is best-effort and the endpoint is owner-only. The workspace FK is `SET_NULL` so the trail survives deletion.

**Consequences:** The trail answers "who did what and when" without becoming a content archive. Some forensic detail is lost by design. Audit failures are logged but never fail the user action.

---

## ADR-030 — Separate development and production Compose projects

**Context:** The machine already runs unrelated PostgreSQL/Redis containers. A production stack that reused the same project name, ports or volumes could destroy or block local work.

**Decision:** `docker-compose.prod.yml` uses project name `knowledgeos-prod`, its own named volumes, no published database/Redis ports, and binds only the frontend to `127.0.0.1:8080`. TLS is expected to terminate in front of it; `SECURE_SSL_REDIRECT` and secure cookies are environment flags.

**Consequences:** Both stacks can coexist. The production-like stack is reproducible but not a substitute for a real host with TLS, backups and monitoring. Development credentials and the development secret key are rejected by `prod.py`.
