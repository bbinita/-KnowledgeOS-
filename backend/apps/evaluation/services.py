"""Evaluation orchestration: seed, retrieve, answer, judge, store, clean up."""

import logging
import time

from django.utils import timezone

from apps.common.exceptions import ServiceUnavailable
from apps.documents.ingestion.chunking import ChunkingConfig
from apps.evaluation.dataset import dataset_file_name, seed_evaluation_workspace
from apps.evaluation.judge import JudgeError, judge_answer
from apps.integrations.llm import LLMError
from apps.rag.models import RagQuery
from apps.rag.services import answer_question
from apps.retrieval.services import retrieve

from .metrics import (
    aggregate_retrieval,
    citation_precision,
    relevant_chunk_ids,
    score_retrieval,
)
from .models import EvaluationRun

logger = logging.getLogger("apps.evaluation")


def run_retrieval(dataset: dict, workspace, mode: str, top_k: int) -> dict:
    rows = []
    per_question = []
    for item in dataset["questions"]:
        if not item.get("answerable", True):
            continue
        total_relevant = len(relevant_chunk_ids(workspace, item))
        retrieved = retrieve(
            workspace=workspace,
            question=item["question"],
            mode=mode,
            top_k=top_k,
            min_similarity=0.0,
        )
        scored = score_retrieval(retrieved, item, total_relevant)
        rows.append(scored)
        per_question.append(
            {
                "question": item["question"],
                **scored,
            }
        )
    return {"summary": aggregate_retrieval(rows), "questions": per_question}


def run_answers(
    *,
    dataset: dict,
    workspace,
    user,
    retrieval_mode: str,
    top_k: int,
    use_judge: bool,
    sleep_seconds: float,
) -> dict:
    rows = []
    questions = dataset["questions"]

    for index, item in enumerate(questions):
        row: dict = {
            "question": item["question"],
            "answerable": item.get("answerable", True),
            "expected_answer": item.get("expected_answer", ""),
        }
        try:
            query = answer_question(
                workspace=workspace,
                user=user,
                question=item["question"],
                retrieval_mode=retrieval_mode,
                top_k=top_k,
            )
        except ServiceUnavailable as exc:
            row.update(
                {
                    "status": "failed",
                    "error": str(getattr(exc, "detail", exc))[:500],
                    "citations": 0,
                    "judge": None,
                }
            )
            rows.append(row)
            if sleep_seconds and index < len(questions) - 1:
                time.sleep(sleep_seconds)
            continue

        citations = list(query.citations.values("filename", "quote", "page_start", "page_end"))
        row.update(
            {
                "status": query.status,
                "answer": (query.answer or "")[:4000],
                "citations": len(citations),
                "retrieved_chunks": query.retrieved_chunk_count,
                "citation_precision": citation_precision(query, item),
                "total_tokens": query.total_tokens,
                "latency_ms": query.latency_ms,
                "judge": None,
            }
        )

        if use_judge and query.status == RagQuery.Status.ANSWERED:
            try:
                row["judge"] = judge_answer(
                    question=item["question"],
                    expected_answer=item.get("expected_answer", ""),
                    answer=query.answer,
                    citations=[
                        {
                            "filename": citation["filename"],
                            "page_start": citation["page_start"],
                            "page_end": citation["page_end"],
                            "quote": citation["quote"],
                        }
                        for citation in citations
                    ],
                )
            except (JudgeError, LLMError) as exc:
                row["judge_error"] = str(exc)[:500]

        rows.append(row)
        if sleep_seconds and index < len(questions) - 1:
            time.sleep(sleep_seconds)

    return _aggregate_answers(rows)


def _aggregate_answers(rows: list[dict]) -> dict:
    answerable = [row for row in rows if row.get("answerable", True)]
    unanswerable = [row for row in rows if not row.get("answerable", True)]
    judged = [row["judge"] for row in rows if row.get("judge")]

    def average(values: list[float]) -> float | None:
        return sum(values) / len(values) if values else None

    status_counts: dict[str, int] = {}
    for row in rows:
        status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1

    return {
        "summary": {
            "questions": len(rows),
            "answerable": len(answerable),
            "unanswerable": len(unanswerable),
            "answered": status_counts.get("answered", 0),
            "insufficient_evidence": status_counts.get("insufficient_evidence", 0),
            "failed": status_counts.get("failed", 0),
            "answered_rate": (
                sum(1 for row in answerable if row["status"] == "answered") / len(answerable)
                if answerable
                else None
            ),
            "insufficient_accuracy": (
                sum(1 for row in unanswerable if row["status"] == "insufficient_evidence")
                / len(unanswerable)
                if unanswerable
                else None
            ),
            "judged": len(judged),
            "faithfulness": average([row["scores"]["faithfulness"] for row in judged]),
            "relevance": average([row["scores"]["relevance"] for row in judged]),
            "completeness": average([row["scores"]["completeness"] for row in judged]),
            "citation_support": average([row["scores"]["citation_support"] for row in judged]),
            "citation_precision": average(
                [
                    row["citation_precision"]
                    for row in answerable
                    if row.get("citation_precision") is not None
                ]
            ),
            "average_tokens": average(
                [row["total_tokens"] for row in rows if row.get("total_tokens") is not None]
            ),
            "average_latency_ms": average(
                [row["latency_ms"] for row in rows if row.get("latency_ms") is not None]
            ),
        },
        "questions": rows,
    }


def run_evaluation(
    *,
    dataset: dict,
    config: dict,
    modes: list[str],
    retrieval_mode: str,
    top_k: int,
    evaluate_answers: bool,
    use_judge: bool,
    sleep_seconds: float,
    actor=None,
) -> EvaluationRun:
    run = EvaluationRun.objects.create(
        dataset_name=dataset.get("name", dataset_file_name()),
        created_by=actor if getattr(actor, "pk", None) else None,
        status=EvaluationRun.Status.RUNNING,
        config={
            **config,
            "modes": modes,
            "answer_mode": retrieval_mode if evaluate_answers else None,
            "judge": use_judge if evaluate_answers else False,
            "sleep_seconds": sleep_seconds,
        },
        started_at=timezone.now(),
    )

    workspace = None
    eval_user = None
    try:
        chunking = ChunkingConfig(
            size_chars=config["chunk_size"],
            overlap_chars=config["overlap"],
            min_chars=config["min_chars"],
            respect_page_boundaries=config["respect_page_boundaries"],
        ).validated()

        eval_user, workspace, chunk_count = seed_evaluation_workspace(dataset, chunking)
        run.config["chunks"] = chunk_count
        run.config["documents"] = len(dataset["documents"])

        retrieval: dict[str, dict] = {}
        for mode in modes:
            retrieval[mode] = run_retrieval(dataset, workspace, mode, top_k)
        run.retrieval_metrics = retrieval

        if evaluate_answers:
            run.answer_metrics = run_answers(
                dataset=dataset,
                workspace=workspace,
                user=eval_user,
                retrieval_mode=retrieval_mode,
                top_k=top_k,
                use_judge=use_judge,
                sleep_seconds=sleep_seconds,
            )

        run.status = EvaluationRun.Status.COMPLETED
        run.finished_at = timezone.now()
        run.error_message = ""
        run.save()
        logger.info(
            "evaluation.completed",
            extra={
                "run_id": str(run.id),
                "retrieval": {mode: data["summary"] for mode, data in retrieval.items()},
                "answers": run.answer_metrics.get("summary"),
            },
        )
        return run
    except Exception as exc:
        run.status = EvaluationRun.Status.FAILED
        run.error_message = str(exc)[:2000]
        run.finished_at = timezone.now()
        run.save()
        logger.exception("evaluation.failed", extra={"run_id": str(run.id)})
        raise
    finally:
        from apps.evaluation.dataset import cleanup_evaluation_workspace

        cleanup_evaluation_workspace(eval_user, workspace)
