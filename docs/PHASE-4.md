# Phase 4 — Evaluation, quality and observability

**Deliverable:** evidence that the retrieval and answer pipeline behaves as claimed, and visibility into when it does not. Every reported number in this document comes from a stored `EvaluationRun` or from stored `RagQuery` / `UserFeedback` rows. Nothing is typed in by hand.

Verified: 125 backend tests, ruff lint/format, production frontend build, a completed stored evaluation run, and a staff-only quality page that reads the same API the docs quote.

---

## What was built

| Area | Implementation |
|---|---|
| Hand-checked dataset | `docs/evaluation/retrieval-dataset.json` — 4 purpose-written documents, 11 questions, expected document, expected phrases and a human expected answer |
| Retrieval metrics | Precision@K, Recall@K, MRR and hit rate, computed deterministically in `apps/evaluation/metrics.py` |
| Answer metrics | Faithfulness, relevance, completeness and citation support from an LLM judge; citation precision computed from stored citations |
| Stored runs | `EvaluationRun` with config snapshot, per-mode metrics, per-question trace and judge raw output |
| Commands | `evaluate_retrieval` (retrieval only) and `evaluate_quality` (retrieval + answers + judge) |
| API | `GET /api/v1/evaluation/runs/` and `/{id}/`, staff only |
| Frontend | `/quality` staff page: per-mode table, answer scores, run configuration, failure state |
| Feedback | Helpful / not helpful with reason and comment on Ask results and assistant chat messages |
| Analytics | 7/30/90-day workspace query, latency, token, feedback, document and generation-failure aggregates |
| Dashboard | Four additional seven-day counters from stored rows |

---

## Dataset

The dataset is a **regression smoke set**, not a benchmark. It exists to catch pipeline breakage (wrong document retrieved, citation drift, JSON parsing, prompt regression), not to estimate quality on arbitrary research papers.

- 4 documents written for the set: RAG, chunking, vector search, hybrid search.
- 11 questions, one expected document and 2–3 expected phrases each.
- Each question also has a concise human `expected_answer`, used only by the judge.
- All 11 questions are answerable. There is no unanswerable question in this set, so `insufficient_accuracy` is `null` rather than a fabricated score.
- Relevance rule: a retrieved chunk counts as relevant when it belongs to the expected document **and** contains at least one expected phrase. This survives chunk-size changes and does not overfit to one chunk id.

The corpus is seeded through the same `chunk_document` and embedding provider as real ingestion. It is inserted into a throwaway workspace and deleted after the run, so evaluation documents never appear in a user's workspace.

---

## Reported run

| Field | Value |
|---|---|
| Run id | `e2e734db-72ff-45ba-a362-af57a05ace42` |
| Dataset | KnowledgeOS retrieval smoke set (hand-checked) |
| Started / finished | 2026-12-10 15:58:08Z / 16:01:11Z |
| Top-K | 5 |
| Chunking | 1400 chars, 200 overlap, min 120, page boundaries respected |
| Embeddings | `BAAI/bge-small-en-v1.5` (384 dimensions, local) |
| Generation / judge | `qwen/qwen3.8-27b` via Groq's OpenAI-compatible endpoint |
| Answer retrieval mode | `hybrid` |

### Retrieval

| Mode | Precision@5 | Recall@5 | MRR | Hit rate |
|---|---:|---:|---:|---:|
| semantic | 0.170 | 1.000 | 0.894 | 1.000 |
| hybrid | 0.273 | 1.000 | 0.955 | 1.000 |
| keyword | 0.249 | 1.000 | 1.000 | 1.000 |

What this says:

- Every mode retrieved at least one relevant chunk for every question (recall 1.0, hit rate 1.0).
- Hybrid roughly doubles semantic precision and improves MRR over semantic. That is the expected direction, but with 11 easy questions it is not statistically strong evidence.
- Keyword MRR is 1.0 because the questions contain the exact phrases used for relevance. This is a property of the smoke set, not proof that keyword search is better. The dataset intentionally mixes paraphrased and exact-phrase questions; a harder set would need more paraphrase and more distractors.

### Answers

| Metric | Value |
|---|---:|
| Questions | 11 |
| Answered | 11 (100%) |
| Insufficient evidence | 0 |
| Failed | 0 |
| Judged | 11 |
| Faithfulness | 1.000 |
| Relevance | 1.000 |
| Completeness | 0.918 |
| Citation support | 1.000 |
| Citation precision | 0.970 |
| Average tokens | 1594.9 |
| Average latency | 10,204.9 ms |

Average latency is inflated by free-tier rate limiting: the provider returned HTTP 429 on several calls and the OpenAI client retried with backoff. It is recorded honestly rather than trimmed out. It is not a latency benchmark.

### Experiments

The commands expose knobs rather than hiding them, but not every combination was swept for this report:

| Experiment | Status |
|---|---|
| semantic vs hybrid vs keyword | Measured in the reported run |
| Top-K | `--top-k` supported; one value (5) reported |
| Chunk size and overlap | `--chunk-size`, `--overlap` supported; one value (1400/200) reported |
| Embedding model | Requires a schema dimension change and full re-embedding; not compared |
| Reranker | Not implemented; RRF is the baseline |

A sweep should be run on the harder corpus described in the limitations before making claims about the best configuration.

---

## How the metrics are computed

### Retrieval

For each question:

- **Relevant chunks** = chunks in the expected document that contain at least one expected phrase.
- **Precision@K** = relevant retrieved / K.
- **Recall@K** = relevant retrieved / total relevant chunks.
- **MRR** = 1 / rank of the first relevant result, or 0 if none.
- **Hit rate** = 1 if at least one relevant result appears, else 0.

Aggregates are means over questions. Retrieval runs with `min_similarity=0.0` so the metric measures ranking rather than the production threshold.

### Answers

- **Citation precision** = share of stored citations whose passage belongs to the expected document and contains an expected phrase.
- **Faithfulness / relevance / completeness / citation support** = judge JSON scores, averaged over answered questions. The judge receives the question, expected answer, generated answer and the cited passages only. It is told not to use outside knowledge.
- **Answered rate** = answered / answerable questions.
- **Insufficient accuracy** = insufficient-evidence answers / unanswerable questions; `null` when the dataset has none.

The judge's raw notes, scores, model and token count are stored per question. A malformed judge response is recorded as `judge_error` for that question, not converted into a score.

---

## Ragas

Ragas is **not** a dependency of this project. The evaluation uses a small, transparent implementation because:

1. The dataset is a smoke set with phrase-level relevance, not a Ragas-style corpus with reference answers and contexts for every metric.
2. Ragas adds a large dependency and its own judge/model configuration; with a free-tier provider the extra calls would make runs fragile.
3. The project needed stored, auditable numbers more than a brand name. The implementation is intentionally simple enough to read and change.

If Ragas is added later, its scores should be stored alongside the current metrics rather than replacing them, and the docs should state which judge and model produced each number.

---

## Feedback

A user can rate their own RAG query or an assistant message in a conversation they created:

- Helpful is one click and is stored as an upsert.
- Not helpful opens a dialog with `wrong_answer`, `wrong_citation`, `missing_information` or `other`, plus an optional 2000-character comment.
- A new vote replaces the previous one; a helpful vote clears the reason.
- The API returns `my_feedback` on the query/message so the UI can show the current state.

Feedback is private input to quality review. The analytics endpoint aggregates counts and reasons. The audit trail records that feedback was submitted, with rating and reason, but never the comment text.

---

## Observability

`GET /api/v1/workspaces/{id}/analytics/?days=30` returns:

- query totals and outcome rates, with a daily series;
- p50/p95/average latency, split into retrieval and generation;
- prompt/completion/total tokens and average per query;
- helpful/not-helpful counts, helpful rate and reasons;
- document counts, storage and status breakdown;
- failed briefs and reports in the window.

Every value is computed from stored rows. Unsupported `days` values fall back to 30. Empty windows return zeros or `null`; the frontend renders "no questions in this window" rather than a fake line.

The dashboard adds `queries_7d`, `failed_queries_7d`, `helpful_feedback_7d` and `not_helpful_feedback_7d`, scoped to the caller's workspaces.

---

## Commands

```bash
cd backend

# Retrieval only (no provider calls)
uv run python manage.py evaluate_retrieval --top-k 5 --modes semantic,hybrid,keyword

# Retrieval + answers + judge (provider calls; sleep respects free-tier limits)
uv run python manage.py evaluate_quality --answers --sleep 3 --top-k 5

# Retrieval + answers without judge
uv run python manage.py evaluate_quality --answers --no-judge
```

Both commands write a `running` row first and mark it `completed` or `failed`. A free-tier rate-limit episode interrupted one answer pass; the run was closed as `failed` with a safe message and kept visible rather than deleted. That is why the quality page can show a failed run next to completed ones.

The staff page at `/quality` lists stored runs and shows the mode table, answer scores, status and configuration JSON.

---

## Limitations

- **Small, easy set.** 11 questions, 4 documents, all answerable. High scores show the pipeline works; they do not predict performance on long, messy PDFs.
- **Saturated judge scores.** Faithfulness, relevance and citation support are 1.0 on this set. That is plausible for one-sentence answers with clean passages, but it also means the judge is not discriminating. A harder set is required before treating the judge as a quality signal.
- **Judge bias.** The judge uses the same provider and model as the generator. It shares blind spots and may prefer answers written in the same style. It is a second opinion, not ground truth.
- **No human review log yet.** The dataset's expected answers are hand-written, but the judge scores are not manually adjudicated row by row. The stored per-question trace makes that review possible.
- **Latency is not representative.** Free-tier 429 retries dominate the average. Production latency should be measured separately.
- **No Ragas comparison.** Deliberate; see above.
- **One embedding model and one chunking configuration** are reported. The commands accept `--chunk-size`, `--overlap` and `--top-k`, so variants can be measured, but this document reports one configuration.
