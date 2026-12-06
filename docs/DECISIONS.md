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

## ADR-008 — Local embeddings, OpenAI for generation

**Context:** Cost, privacy and portability. Document text is potentially sensitive; embeddings are the highest-volume AI operation.  
**Decision:** Default embeddings via a local Sentence Transformers model (`BAAI/bge-small-en-v1.5`, 384-dim) behind an adapter. Default LLM is OpenAI `gpt-4.1-mini`, configurable by environment.  
**Consequences:** No per-token embedding cost and no document text sent to a third party for indexing. CPU ingestion is slower (no GPU on this machine). The `vector(384)` dimension is tied to the model; switching requires re-embedding. The provider interface keeps that change contained.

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

## ADR-011 — Filename search in Phase 1, content search in Phase 2

**Context:** Content search requires extracted text, which does not exist until ingestion.  
**Decision:** The Phase 1 document filter searches `original_filename` only. The UI does not imply full-text search.  
**Consequences:** Honest behavior. Phase 2 adds a generated `tsvector` column on chunks and hybrid search; the endpoint gains content results without changing its shape.

---

## ADR-012 — Celery and Redis wired but idle

**Context:** Document ingestion must not run inside HTTP requests. Phase 1 has no expensive work yet.  
**Decision:** Install and configure Celery against Redis; register no tasks until Phase 2. The `Document.status` enum already models pipeline stages.  
**Consequences:** Phase 2 adds tasks without infrastructure changes. No pretend workers, no fake "processing" states in Phase 1.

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
