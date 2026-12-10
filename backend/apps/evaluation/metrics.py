"""Deterministic retrieval metrics and citation-precision helpers.

Answer-quality metrics that need judgement live in `judge.py`; everything here
is computed from stored chunks and returned passages, so it is reproducible.
"""

from apps.documents.models import DocumentChunk
from apps.retrieval.services import RetrievedChunk


def is_relevant(chunk: DocumentChunk, item: dict) -> bool:
    """A chunk is relevant when it comes from the expected document and
    contains at least one hand-checked phrase. Without phrases, any chunk from
    the document counts."""
    if chunk.document.original_filename != item.get("expected_document"):
        return False
    phrases = item.get("expected_phrases", [])
    if not phrases:
        return True
    content = chunk.content.lower()
    return any(phrase.lower() in content for phrase in phrases)


def relevant_chunk_ids(workspace, item: dict) -> set[str]:
    """Count all corpus chunks that would satisfy the question.

    Recall needs the denominator, not only the retrieved hits. This query uses
    the same relevance rule as `is_relevant`, so precision and recall cannot
    disagree about what counts as relevant.
    """
    filename = item.get("expected_document")
    if not filename:
        return set()
    queryset = DocumentChunk.objects.filter(
        workspace=workspace,
        document__original_filename=filename,
    )
    phrases = item.get("expected_phrases", [])
    if phrases:
        from django.db.models import Q

        condition = Q()
        for phrase in phrases:
            condition |= Q(content__icontains=phrase)
        queryset = queryset.filter(condition)
    return {str(value) for value in queryset.values_list("id", flat=True)}


def score_retrieval(retrieved: list[RetrievedChunk], item: dict, total_relevant: int) -> dict:
    relevant = [candidate for candidate in retrieved if is_relevant(candidate.chunk, item)]
    first_rank = None
    for rank, candidate in enumerate(retrieved, start=1):
        if is_relevant(candidate.chunk, item):
            first_rank = rank
            break
    precision = len(relevant) / len(retrieved) if retrieved else 0.0
    recall = min(1.0, len(relevant) / total_relevant) if total_relevant else 0.0
    return {
        "precision": precision,
        "recall": recall,
        "reciprocal_rank": 1.0 / first_rank if first_rank else 0.0,
        "hit": first_rank is not None,
        "first_relevant_rank": first_rank,
        "relevant_retrieved": len(relevant),
        "total_relevant": total_relevant,
        "retrieved": [
            {
                "filename": candidate.chunk.document.original_filename,
                "chunk_index": candidate.chunk.chunk_index,
                "relevant": is_relevant(candidate.chunk, item),
            }
            for candidate in retrieved
        ],
    }


def aggregate_retrieval(rows: list[dict]) -> dict:
    if not rows:
        return {"questions": 0, "precision": 0.0, "recall": 0.0, "mrr": 0.0, "hit_rate": 0.0}
    total = len(rows)
    return {
        "questions": total,
        "precision": sum(row["precision"] for row in rows) / total,
        "recall": sum(row["recall"] for row in rows) / total,
        "mrr": sum(row["reciprocal_rank"] for row in rows) / total,
        "hit_rate": sum(1.0 if row["hit"] else 0.0 for row in rows) / total,
    }


def citation_precision(query, item: dict) -> float | None:
    """Fraction of the answer's citations that point at a relevant chunk.

    A citation can be structurally valid (the marker existed in the retrieved
    passages) and still be unhelpful. This metric checks the cited chunk
    against the same hand-checked relevance rule used for retrieval.
    """
    citations = list(query.citations.all())
    if not citations:
        return None
    relevant = 0
    for citation in citations:
        if citation.chunk is None:
            continue
        if is_relevant(citation.chunk, item):
            relevant += 1
    return relevant / len(citations)
