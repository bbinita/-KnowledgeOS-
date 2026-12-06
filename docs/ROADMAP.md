# Roadmap and phase gates

Five phases, each ending in a working milestone. No phase starts before the previous one is reviewed and verified. No feature is claimed until it is implemented and tested.

---

## Phase 1 — Foundation (complete)

**Deliverable:** register → login → create workspace → upload/manage documents → real dashboard.

Verified: 35 backend tests, lint clean, production frontend build, live HTTP smoke test. See [PHASE-1.md](PHASE-1.md).

**Gate:** isolation, role permissions, upload validation and file cleanup proven by tests.

---

## Phase 2 — Document intelligence and RAG foundation

**Deliverable:** upload a document, ask a question, receive a grounded answer with citations that point to real passages.

### Ingestion

- Celery task pipeline with retries and per-stage status updates.
- PyMuPDF extraction (page-aware), TXT/Markdown readers, normalization and metadata.
- Chunking as a configurable strategy: size, overlap, page awareness, boundary rules.
- `DocumentChunk` with `workspace_id`, page range, char offsets, token count, embedding.
- Chunking experiments: small/medium/large and overlap variants; document retrieval effects with numbers, not impressions.

### Embeddings and storage

- `integrations/embeddings/` interface; local `bge-small-en-v1.5` (384-dim) adapter.
- pgvector migration (`CREATE EXTENSION vector`), `vector(384)` column, HNSW cosine index.
- Re-embedding path documented for model changes.

### Retrieval

- Query embedding, cosine top-K, similarity threshold, workspace filter, metadata filter.
- Hybrid search: PostgreSQL full-text (`tsvector`) + vector scores fused (reciprocal rank fusion), with a comparison against semantic-only.
- Optional reranking after measuring the baseline.

### RAG and citations

- Explicit pipeline: query → retrieval → context assembly → prompt → LLM → citation validation → persistence.
- Prompt separates system rules from untrusted document text.
- Citation objects reference actual chunk ids; unsupported citations are dropped.
- "Insufficient evidence" behavior is a tested path, not a prompt hope.
- Token usage and latency recorded per request.

**Gate:** retrieval and answer quality measured on a small hand-checked set before Phase 3; no invented citations in tests.

---

## Phase 3 — Research capabilities

**Deliverable:** a research assistant, not just a document chatbot.

- Multi-document Q&A with per-document evidence grouping.
- Summarization: whole document, section, key findings, terminology; map-reduce for long inputs.
- Research reports: introduction, findings, concepts, comparisons, evidence, limitations, conclusion — with citations.
- Conversations: multiple sessions, follow-ups, bounded context (summary + recent turns), rename/delete.
- Study tools: questions, flashcards, concept explanations, definitions, glossary.
- Frontend: chat interface with clickable citations, passage inspection, research tools pages.

**Gate:** follow-up context and multi-document comparisons verified with real documents; no unbounded history sent to the model.

---

## Phase 4 — Evaluation, quality and observability

**Deliverable:** evidence that the system is good, and visibility into when it is not.

- Manually verified evaluation dataset (questions, expected answers, relevant passages, expected retrievals).
- Retrieval metrics: Precision@K, Recall@K, MRR.
- Answer metrics: faithfulness, relevance, citation correctness, completeness, insufficient-evidence handling.
- Ragas where useful, with documented limitations; manual review alongside.
- Experiments: embedding models, chunk sizes/overlaps, Top-K, semantic vs hybrid, reranking on/off.
- Observability dashboard: questions, latency split (retrieval vs generation), tokens, cost, error rates, failed jobs, feedback.
- Feedback: helpful/not helpful, wrong answer, wrong citation, missing information.

**Gate:** reported numbers come from stored runs; no fabricated metrics.

---

## Phase 5 — Production readiness and advanced features

**Deliverable:** deployable, hardened, documented portfolio application.

- Security: rate limiting, secure file handling, prompt-injection defenses (documents cannot override system rules or permissions), audit logging, dependency review.
- Reliability: job retries/backoff, constraints, health checks, backups, automated tests in CI.
- Performance: query analysis, indexes, caching, ingestion throughput, streaming responses.
- Controlled research agent: bounded tools, workspace-scoped, plan → search → collect → report with citations.
- Deployment: Docker images for backend/worker/frontend, environment configuration, persistent storage, migrations, monitoring.
- Portfolio artifacts: README, architecture and RAG diagrams, ER diagram, API docs, evaluation results, screenshots, demo video, known limitations.

**Gate:** deployed URL, reproducible deployment steps, no secrets in the repository.

---

## Optional (only after core reliability)

Knowledge graph, concept visualization, mind maps, additional formats, local LLM support, report export (PDF/Markdown).
